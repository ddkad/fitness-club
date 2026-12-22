# REST API фитнес-клуба.
import os
import re
from datetime import date, datetime
from typing import Literal, Optional
from decimal import Decimal
import hmac
from fastapi import Depends, Header
import psycopg
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from contextlib import asynccontextmanager
from db import get_conn

from typing import Annotated
from fastapi import Path

from db import get_conn
from utils import fetch_all, fetch_one

# Получение переменной среды
API_KEY = os.environ.get("API_KEY")

if not API_KEY:
    raise RuntimeError("Переменная окружения API_KEY не задана")

def require_key(x_api_key: str = Header(default="")):
    if not hmac.compare_digest(x_api_key, API_KEY):
        raise HTTPException(
            status_code=401, detail="Нужен корректный X-API-Key"
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    # with get_conn() as conn:
    #     conn.execute("CALL extend_class_schedule(%s)", (90,))
    yield


# Создание эксземпляра приложения
app = FastAPI(
    title="Фитнес-клуб: API",
    version="1.0",
    dependencies=[Depends(require_key)],
    lifespan=lifespan,
)

QUERIES_DIR = os.environ.get("QUERIES_DIR", "/queries")

Id = Annotated[int, Field(ge=1, le=2_147_483_647)]

@app.exception_handler(psycopg.Error)
async def handle_db_error(request, exc: psycopg.Error):
    err = psycopg.errors
    message = exc.diag.message_primary or "Ошибка базы данных"
    if isinstance(exc, err.UniqueViolation):
        code, text = 409, "Запись с такими данными уже существует"
    elif isinstance(exc, psycopg.errors.ForeignKeyViolation):
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Нарушена связь между записями"
            },
        )
    elif isinstance(exc, err.CheckViolation):
        code, text = 400, f"Недопустимые данные (ограничение {exc.diag.constraint_name})"
    elif isinstance(exc, err.NotNullViolation):
        code, text = 400, "Не заполнено обязательное поле или не найден связанный справочник"
    elif isinstance(exc, err.ExclusionViolation):
        code, text = 409, "Конфликт: запись пересекается по времени или датам с существующей"
    elif isinstance(exc, err.RaiseException):
        code, text = 409, message
    elif isinstance(exc, err.NoDataFound):
        code, text = 404, message
    elif isinstance(exc, (err.SerializationFailure, err.DeadlockDetected)):
        code, text = 409, "Конфликт параллельных операций, повторите запрос"
    elif isinstance(exc, err.DataError):
        code, text = 400, "Недопустимое значение поля"
    else:
        code, text = 500, "Внутренняя ошибка базы данных"
    return JSONResponse(status_code=code, content={"detail": text})

def paginate(
    source, select, where, params, sort_map, sort, order, page, page_size, tie_breaker
):
    if sort not in sort_map:
        raise HTTPException(400, f"Сортировка возможна по: {', '.join(sort_map)}")

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    if order.upper() in ["DESC", "ASC"]:
        direction = order.upper()
    else:
        raise HTTPException(400, f"Направление сортировки возможно лишь по: desc или asc")

    with get_conn() as conn:
        total = conn.execute(
            f"SELECT count(*) AS n FROM {source} {where_sql}", params
        ).fetchone()["n"]

        rows = conn.execute(
            f"SELECT {select} FROM {source} {where_sql} "
            f"ORDER BY {sort_map[sort]} {direction}, {tie_breaker} "
            f"LIMIT %(limit)s OFFSET %(offset)s",
            {**params, "limit": page_size, "offset": (page - 1) * page_size},
        ).fetchall()

    return {"items": rows, "total": total, "page": page, "page_size": page_size}

Page = Query(1, ge=1)
PageSize = Query(20, ge=1, le=100)
Order = Query("asc", pattern="^(asc|desc)$")

PHONE = r"^\+?[0-9]{10,15}$"
EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class ClientIn(BaseModel):
    full_name: str = Field(min_length=3, max_length=100)
    email: str = Field(pattern=EMAIL, max_length=100)
    phone: str = Field(pattern=PHONE)
    birth_date: date
    emergency_contact: Optional[str] = Field(default=None, max_length=100)

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, v):
        return v.strip().lower() if isinstance(v, str) else v
    
    @field_validator("birth_date")
    @classmethod
    def not_future(cls, v):
        if v > date.today():
            raise ValueError("дата рождения не может быть в будущем")
        return v

    @field_validator("full_name", mode="before")
    @classmethod
    def normalize_name(cls, v):
        if isinstance(v, str):
            v = " ".join(v.split())
        return v


class TrainerIn(BaseModel):
    full_name: str = Field(min_length=3, max_length=100)
    phone: str = Field(pattern=PHONE)
    class_type_ids: list[Id] = Field(default_factory=list)

    @field_validator("full_name", mode="before")
    @classmethod
    def normalize_name(cls, v):
        if isinstance(v, str):
            v = " ".join(v.split())
        return v

    @field_validator("class_type_ids")
    @classmethod
    def unique_class_types(cls, v):
        if len(v) != len(set(v)):
            raise ValueError("Виды занятий не должны повторяться")
        return v


class MembershipTypeIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    duration_days: int = Field(gt=0)
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    visits_limit: Optional[Id] = None


class ClassIn(BaseModel):
    class_type_id: Id
    trainer_id: Id
    hall_id: Id
    starts_at: datetime
    capacity: int = Field(gt=0)

    @field_validator("starts_at")
    @classmethod
    def validate_timezone(cls, v):
        if v.tzinfo is None or v.utcoffset() is None:
            raise ValueError("Необходимо указать часовой пояс")
        return v

class MembershipIn(BaseModel):
    client_id: Id
    type_id: Id
    start_date: Optional[date] = None
    method: Literal["card", "cash", "transfer"]


class BookingIn(BaseModel):
    client_id: Id
    class_id: Id


class MarkIn(BaseModel):
    status: Literal["attended", "missed"]

PathId = Annotated[int, Path(ge=1, le=2_147_483_647)]


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/halls")
def halls():
    return fetch_all("SELECT hall_id, name, capacity FROM halls ORDER BY hall_id")


@app.get("/api/class-types")
def class_types():
    return fetch_all("SELECT class_type_id, name, duration_min FROM class_types ORDER BY name")


CLIENT_SORT = {
    "full_name": "c.full_name",
    "registered_at": "c.registered_at",
    "client_id": "c.client_id"
}

@app.get("/api/clients")
def list_clients(
        search: Optional[str] = None,
        sort: str = "full_name",
        order: str = Order,
        page: int = Page,
        page_size: int = PageSize
    ):
    where, params = [], {}
    if search:
        where.append("(c.full_name ILIKE %(q)s OR c.email ILIKE %(q)s OR c.phone LIKE %(q)s)")
        params["q"] = f"%{search}%"
    return paginate(
        "clients c",
        "c.client_id, c.full_name, c.email, c.phone, c.registered_at",
        where,
        params,
        CLIENT_SORT,
        sort,
        order,
        page,
        page_size,
        "c.client_id",
    )


@app.get("/api/clients/{client_id}")
def get_client(client_id: PathId):
    row = fetch_one(
        "SELECT c.client_id, c.full_name, c.email, c.phone, c.registered_at, "
        "p.birth_date, p.emergency_contact "
        "FROM clients c LEFT JOIN client_profiles p ON p.client_id = c.client_id "
        "WHERE c.client_id = %s", (client_id,))
    if row is None:
        raise HTTPException(404, "Клиент не найден")
    return row


@app.post("/api/clients", status_code=201)
def create_client(body: ClientIn):
    return fetch_one("SELECT fn_register_client(%s, %s, %s, %s, %s) AS client_id",
                     (body.full_name, body.email, body.phone, body.birth_date, body.emergency_contact))


@app.put("/api/clients/{client_id}")
def update_client(client_id: PathId, body: ClientIn):
    with get_conn() as conn:
        cur = conn.execute("UPDATE clients SET full_name = %s, email = %s, phone = %s WHERE client_id = %s",
                           (body.full_name, body.email, body.phone, client_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "Клиент не найден")
        conn.execute(
            """
    INSERT INTO client_profiles (client_id, birth_date, emergency_contact)
    VALUES (%s, %s, %s)
    ON CONFLICT (client_id)
    DO UPDATE SET
        birth_date = EXCLUDED.birth_date,
        emergency_contact = EXCLUDED.emergency_contact
    """,
            (client_id, body.birth_date, body.emergency_contact),
        )
    return {"updated": client_id}


@app.delete("/api/clients/{client_id}")
def delete_client(client_id: PathId):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM clients WHERE client_id = %s", (client_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Клиент не найден")
    return {"deleted": client_id}



TRAINER_SELECT = (
    "SELECT t.trainer_id, t.full_name, t.phone, t.hired_at, "
    "COALESCE(array_agg(ct.name ORDER BY ct.name) FILTER (WHERE ct.name IS NOT NULL), '{}') AS class_types "
    "FROM trainers t "
    "LEFT JOIN trainer_class_types x ON x.trainer_id = t.trainer_id "
    "LEFT JOIN class_types ct ON ct.class_type_id = x.class_type_id "
)


@app.get("/api/trainers")
def list_trainers():
    return fetch_all(TRAINER_SELECT + "GROUP BY t.trainer_id ORDER BY t.full_name")


def _save_specializations(conn, trainer_id, ids):
    bad = conn.execute(
        """
        SELECT 1
        FROM classes
        WHERE trainer_id = %s
          AND status = 'scheduled'
          AND starts_at > now()
          AND class_type_id <> ALL(%s::int[])
        LIMIT 1
        """,
        (trainer_id, ids),
    ).fetchone()

    if bad:
        raise HTTPException(
            status_code=409,
            detail="У тренера есть будущие занятия по этому виду",
        )

    conn.execute(
        "DELETE FROM trainer_class_types WHERE trainer_id = %s",
        (trainer_id,),
    )

    if ids:
        conn.execute(
            """
            INSERT INTO trainer_class_types (trainer_id, class_type_id)
            SELECT %s, unnest(%s::int[])
            """,
            (trainer_id, ids),
        )


@app.post("/api/trainers", status_code=201)
def create_trainer(body: TrainerIn):
    with get_conn() as conn:
        row = conn.execute("INSERT INTO trainers (full_name, phone) VALUES (%s, %s) RETURNING trainer_id",
                           (body.full_name, body.phone)).fetchone()
        _save_specializations(conn, row["trainer_id"], body.class_type_ids)
    return row


@app.put("/api/trainers/{trainer_id}")
def update_trainer(trainer_id: PathId, body: TrainerIn):
    with get_conn() as conn:
        cur = conn.execute("UPDATE trainers SET full_name = %s, phone = %s WHERE trainer_id = %s",
                           (body.full_name, body.phone, trainer_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "Тренер не найден")
        _save_specializations(conn, trainer_id, body.class_type_ids)
    return {"updated": trainer_id}


@app.delete("/api/trainers/{trainer_id}")
def delete_trainer(trainer_id: PathId):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM trainers WHERE trainer_id = %s", (trainer_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Тренер не найден")
    return {"deleted": trainer_id}



@app.get("/api/membership-types")
def list_membership_types():
    return fetch_all("SELECT type_id, name, duration_days, price, visits_limit "
                     "FROM membership_types ORDER BY price")


@app.post("/api/membership-types", status_code=201)
def create_membership_type(body: MembershipTypeIn):
    return fetch_one("INSERT INTO membership_types (name, duration_days, price, visits_limit) "
                     "VALUES (%s, %s, %s, %s) RETURNING type_id",
                     (body.name, body.duration_days, body.price, body.visits_limit))


@app.put("/api/membership-types/{type_id}")
def update_membership_type(type_id: PathId, body: MembershipTypeIn):
    with get_conn() as conn:
        cur = conn.execute("UPDATE membership_types SET name = %s, duration_days = %s, price = %s, "
                           "visits_limit = %s WHERE type_id = %s",
                           (body.name, body.duration_days, body.price, body.visits_limit, type_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "Вид абонемента не найден")
    return {"updated": type_id}


@app.delete("/api/membership-types/{type_id}")
def delete_membership_type(type_id: PathId):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM membership_types WHERE type_id = %s", (type_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Вид абонемента не найден")
    return {"deleted": type_id}



CLASS_SORT = {"starts_at": "starts_at", "free_seats": "free_seats",
              "class_type": "class_type", "trainer": "trainer"}


@app.get("/api/classes")
def list_classes(date_from: Optional[date] = None, date_to: Optional[date] = None,
                 trainer_id: Optional[Id] = None, class_type_id: Optional[Id] = None,
                 hall_id: Optional[Id] = None, only_free: bool = False,
                 sort: str = "starts_at", order: str = Order,
                 page: int = Page, page_size: int = PageSize):
    where, params = [], {}
    if date_from and date_to and date_from > date_to:
        raise HTTPException(
            422,
            "Начальная дата не может быть позже конечной"
        )
    if date_from:
        where.append("starts_at >= %(date_from)s::date")
        params["date_from"] = date_from
    if date_to:
        where.append("starts_at < %(date_to)s::date + 1")
        params["date_to"] = date_to
    for name, value in (("trainer_id", trainer_id), ("class_type_id", class_type_id), ("hall_id", hall_id)):
        if value is not None:
            where.append(f"{name} = %({name})s")
            params[name] = value
    if only_free:
        where.append("free_seats > 0 AND status = 'scheduled'")
    return paginate(
        "v_class_schedule",
        "class_id, starts_at, ends_at, status, class_type, trainer, hall, capacity, taken, free_seats",
        where,
        params,
        CLASS_SORT,
        sort,
        order,
        page,
        page_size,
        "class_id",
    )


CLASS_INSERT = ("INSERT INTO classes (class_type_id, trainer_id, hall_id, starts_at, ends_at, capacity) "
                "VALUES (%(ct)s, %(tr)s, %(h)s, %(st)s::timestamptz, "
                "%(st)s::timestamptz + make_interval(mins => "
                "(SELECT duration_min FROM class_types WHERE class_type_id = %(ct)s)), %(cap)s) "
                "RETURNING class_id")


def _class_params(body: ClassIn):
    return {"ct": body.class_type_id, "tr": body.trainer_id, "h": body.hall_id,
            "st": body.starts_at, "cap": body.capacity}


@app.post("/api/classes", status_code=201)
def create_class(body: ClassIn):
    return fetch_one(CLASS_INSERT, _class_params(body))


@app.put("/api/classes/{class_id}")
def update_class(class_id: PathId, body: ClassIn):
    params = _class_params(body) | {"id": class_id}

    with get_conn() as conn:
        current = conn.execute(
            """
            SELECT capacity
            FROM classes
            WHERE class_id = %s
            FOR UPDATE
            """,
            (class_id,),
        ).fetchone()

        if current is None:
            raise HTTPException(404, "Занятие не найдено")

        taken = conn.execute(
            """
            SELECT count(*) AS n
            FROM bookings
            WHERE class_id = %s
              AND status NOT IN ('cancelled')
            """,
            (class_id,),
        ).fetchone()["n"]

        if body.capacity < taken:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Нельзя установить вместимость {body.capacity}: "
                    f"на занятие уже записано {taken} клиентов"
                ),
            )

        conn.execute(
            """
            UPDATE classes
            SET class_type_id = %(ct)s,
                trainer_id = %(tr)s,
                hall_id = %(h)s,
                starts_at = %(st)s::timestamptz,
                ends_at = %(st)s::timestamptz +
                    make_interval(
                        mins => (
                            SELECT duration_min
                            FROM class_types
                            WHERE class_type_id = %(ct)s
                        )
                    ),
                capacity = %(cap)s
            WHERE class_id = %(id)s
            """,
            params,
        )

    return {"updated": class_id}


@app.delete("/api/classes/{class_id}")
def delete_class(class_id: PathId):
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM classes WHERE class_id = %s", (class_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "Занятие не найдено")
    return {"deleted": class_id}


@app.post("/api/classes/{class_id}/cancel")
def cancel_class(class_id: PathId):
    return fetch_one("SELECT fn_cancel_class(%s) AS cancelled_bookings", (class_id,))



MEMBERSHIP_SORT = {"start_date": "start_date", "end_date": "end_date", "client": "client"}


@app.get("/api/memberships")
def list_memberships(client_id: Optional[Id] = None, active_only: bool = False,
                     sort: str = "start_date", order: str = Order,
                     page: int = Page, page_size: int = PageSize):
    where, params = [], {}
    if client_id is not None:
        where.append("client_id = %(client_id)s")
        params["client_id"] = client_id
    if active_only:
        where.append("is_active")
    return paginate(
        "v_membership_status",
        "membership_id, client_id, client, membership_type, start_date, end_date, "
        "visits_limit, used, remaining, is_active",
        where,
        params,
        MEMBERSHIP_SORT,
        sort,
        order,
        page,
        page_size,
        "membership_id",
    )


@app.post("/api/memberships", status_code=201)
def buy_membership(body: MembershipIn):
    return fetch_one("SELECT fn_buy_membership(%s, %s, %s, %s) AS membership_id",
                     (body.client_id, body.type_id, body.start_date, body.method))



BOOKING_SOURCE = ("bookings b JOIN clients c ON c.client_id = b.client_id "
                  "JOIN classes cl ON cl.class_id = b.class_id "
                  "JOIN class_types ct ON ct.class_type_id = cl.class_type_id")
BOOKING_SORT = {"starts_at": "cl.starts_at", "booked_at": "b.booked_at", "status": "b.status"}


@app.get("/api/bookings")
def list_bookings(client_id: Optional[Id] = None, class_id: Optional[Id] = None,
                  status: Optional[Literal["booked", "attended", "missed", "cancelled"]] = None,
                  sort: str = "starts_at", order: str = Order,
                  page: int = Page, page_size: int = PageSize):
    where, params = [], {}
    for name, value in (("client_id", client_id), ("class_id", class_id), ("status", status)):
        if value is not None:
            where.append(f"b.{name} = %({name})s")
            params[name] = value
    return paginate(
        BOOKING_SOURCE,
        "b.booking_id, b.client_id, c.full_name AS client, b.class_id, "
        "ct.name AS class_type, cl.starts_at, b.status, b.booked_at",
        where,
        params,
        BOOKING_SORT,
        sort,
        order,
        page,
        page_size,
        "b.booking_id",
    )

@app.post("/api/bookings", status_code=201)
def book_class(body: BookingIn):
    return fetch_one("SELECT fn_book_class(%s, %s) AS booking_id", (body.client_id, body.class_id))


@app.post("/api/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: PathId):
    fetch_one("SELECT fn_cancel_booking(%s)", (booking_id,))
    return {"cancelled": booking_id}


@app.post("/api/bookings/{booking_id}/mark")
def mark_booking(booking_id: PathId, body: MarkIn):
    fetch_one("SELECT fn_mark_booking(%s, %s)", (booking_id, body.status))
    return {"marked": booking_id, "status": body.status}


def _report_files():
    if not os.path.isdir(QUERIES_DIR):
        return {}
    return {f[:3]: os.path.join(QUERIES_DIR, f)
            for f in sorted(os.listdir(QUERIES_DIR)) if re.fullmatch(r"q\d{2}_.*\.sql", f)}


def _report_title(path):
    with open(path, encoding="utf-8") as fh:
        return fh.readline().replace("-- Название:", "").strip()


@app.get("/api/reports")
def list_reports():
    return [{"id": rid, "title": _report_title(path)} for rid, path in _report_files().items()]


@app.get("/api/reports/monthly-revenue")
def monthly_revenue():
    return fetch_all("SELECT month, membership_type, payments_count, revenue "
                     "FROM mv_monthly_revenue ORDER BY month, membership_type")


@app.post("/api/reports/refresh")
def refresh_reports():
    fetch_one("SELECT fn_refresh_reports()")
    return {"refreshed": "mv_monthly_revenue"}


@app.get("/api/reports/{report_id}")
def run_report(report_id: str):
    files = _report_files()
    if report_id not in files:
        raise HTTPException(404, "Отчёт не найден")
    with open(files[report_id], encoding="utf-8") as fh:
        sql = fh.read()
    return {"id": report_id, "title": _report_title(files[report_id]), "rows": fetch_all(sql)}


@app.get("/api/audit")
def audit(table_name: Optional[str] = None, limit: int = Query(50, ge=1, le=500)):
    return fetch_all(
        "SELECT audit_id, table_name, operation, record_id, changed_at, changed_by, old_data, new_data "
        "FROM audit_log WHERE (%(t)s::text IS NULL OR table_name = %(t)s) "
        "ORDER BY audit_id DESC LIMIT %(l)s", {"t": table_name, "l": limit})


STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
if os.path.isdir(STATIC_DIR):
    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
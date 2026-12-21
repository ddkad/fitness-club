
REVOKE ALL ON ALL TABLES IN SCHEMA public
FROM
    PUBLIC;

REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA public
FROM
    PUBLIC;

GRANT USAGE ON SCHEMA public TO :"app_user";

GRANT
SELECT
    ON clients,
    client_profiles,
    membership_types,
    memberships,
    payments,
    trainers,
    class_types,
    trainer_class_types,
    halls,
    classes,
    bookings,
    audit_log,
    v_class_schedule,
    v_membership_status,
    mv_monthly_revenue TO :"app_user";

GRANT
INSERT
,
UPDATE
,
    DELETE ON clients,
    client_profiles,
    trainers,
    trainer_class_types,
    classes,
    membership_types TO :"app_user";

GRANT EXECUTE ON FUNCTION fn_register_client(text, text, text, date, text),
fn_buy_membership(integer, integer, date, text),
fn_book_class(integer, integer),
fn_cancel_booking(integer),
fn_mark_booking(integer, text),
fn_cancel_class(integer),
fn_refresh_reports(),
fn_active_membership(integer, date),
fn_membership_used(integer) TO :"app_user";


GRANT USAGE,
SELECT
    ON SEQUENCE trainers_trainer_id_seq,
    membership_types_type_id_seq,
    classes_class_id_seq TO :"app_user";
from marshmallow import Schema, ValidationError, fields, validate

ALL_STATUSES = [
    "submitted",
    "under_review",
    "verified",
    "assigned",
    "in_progress",
    "resolved",
    "citizen_confirmation",
    "closed",
    "rejected",
    "reopened",
    "escalated",
]


class RegisterSchema(Schema):
    full_name = fields.Str(required=True, validate=validate.Length(min=2, max=120))
    email = fields.Email(required=True, validate=validate.Length(max=160))
    phone = fields.Str(load_default=None, allow_none=True, validate=validate.Length(max=20))
    password = fields.Str(required=True, validate=validate.Length(min=8, max=128))
    ward_number = fields.Str(load_default=None, allow_none=True, validate=validate.Length(max=32))
    city = fields.Str(load_default="Vasai-Virar", validate=validate.Length(min=2, max=80))


class ProfileUpdateSchema(Schema):
    full_name = fields.Str(validate=validate.Length(min=2, max=120))
    phone = fields.Str(allow_none=True, validate=validate.Length(max=20))
    city = fields.Str(validate=validate.Length(min=2, max=80))
    ward_number = fields.Str(allow_none=True, validate=validate.Length(max=32))
    current_password = fields.Str(load_default=None, allow_none=True)
    new_password = fields.Str(load_default=None, allow_none=True, validate=validate.Length(min=8, max=128))


class LoginSchema(Schema):
    email = fields.Email(required=True)
    password = fields.Str(required=True, validate=validate.Length(min=1))


class AIAnalyzeSchema(Schema):
    title = fields.Str(load_default="", validate=validate.Length(max=200))
    description = fields.Str(load_default="", validate=validate.Length(max=4000))
    location_address = fields.Str(load_default="", validate=validate.Length(max=255))
    latitude = fields.Float(load_default=None, allow_none=True, validate=validate.Range(min=-90, max=90))
    longitude = fields.Float(load_default=None, allow_none=True, validate=validate.Range(min=-180, max=180))


class ComplaintStatusUpdateSchema(Schema):
    status = fields.Str(required=True, validate=validate.OneOf(ALL_STATUSES))
    remarks = fields.Str(required=True, validate=validate.Length(min=5, max=2000))
    assigned_officer_id = fields.Int(load_default=None, allow_none=True)


class AssignmentResponseSchema(Schema):
    action = fields.Str(required=True, validate=validate.OneOf(["accept", "reject"]))
    reason = fields.Str(load_default="", validate=validate.Length(max=255))


class FeedbackSchema(Schema):
    rating = fields.Int(required=True, validate=validate.Range(min=1, max=5))
    comment = fields.Str(load_default="", validate=validate.Length(max=1000))
    confirm_close = fields.Boolean(load_default=False)


class ReopenSchema(Schema):
    reason = fields.Str(required=True, validate=validate.Length(min=8, max=255))


class EscalateSchema(Schema):
    reason = fields.Str(
        load_default="SLA deadline breached — escalated for supervisor review.",
        validate=validate.Length(min=5, max=255),
    )


class OfficerEscalationRequestSchema(Schema):
    mode = fields.Str(required=True, validate=validate.OneOf(["escalate", "reassignment"]))
    reason = fields.Str(required=True, validate=validate.Length(min=8, max=255))


class AdminAssignSchema(Schema):
    department_id = fields.Int(required=True)
    officer_id = fields.Int(load_default=None, allow_none=True)
    remarks = fields.Str(load_default="Assigned by Super Admin.", validate=validate.Length(min=3, max=500))


class AdminCreateUserSchema(Schema):
    full_name = fields.Str(required=True, validate=validate.Length(min=2, max=120))
    email = fields.Email(required=True, validate=validate.Length(max=160))
    phone = fields.Str(load_default=None, allow_none=True, validate=validate.Length(max=20))
    password = fields.Str(required=True, validate=validate.Length(min=8, max=128))
    role = fields.Str(required=True, validate=validate.OneOf(["citizen", "officer", "auditor", "admin"]))
    department_id = fields.Int(load_default=None, allow_none=True)
    city = fields.Str(load_default="Mumbai", validate=validate.Length(min=2, max=80))
    ward_number = fields.Str(load_default=None, allow_none=True, validate=validate.Length(max=32))


class DepartmentCreateSchema(Schema):
    code = fields.Str(required=True, validate=validate.Length(min=2, max=32))
    name = fields.Str(required=True, validate=validate.Length(min=3, max=120))
    description = fields.Str(load_default="", validate=validate.Length(max=500))
    default_sla_hours = fields.Int(load_default=72, validate=validate.Range(min=6, max=720))
    contact_email = fields.Email(load_default=None, allow_none=True)


class DepartmentUpdateSchema(Schema):
    name = fields.Str(validate=validate.Length(min=3, max=120))
    description = fields.Str(validate=validate.Length(max=500))
    default_sla_hours = fields.Int(validate=validate.Range(min=6, max=720))
    contact_email = fields.Email(allow_none=True)
    is_active = fields.Boolean()


class CategoryCreateSchema(Schema):
    name = fields.Str(required=True, validate=validate.Length(min=3, max=100))
    description = fields.Str(load_default="", validate=validate.Length(max=255))
    default_department_id = fields.Int(load_default=None, allow_none=True)
    default_sla_hours = fields.Int(load_default=48, validate=validate.Range(min=6, max=720))


class UserUpdateSchema(Schema):
    role = fields.Str(validate=validate.OneOf(["citizen", "officer", "auditor", "admin"]))
    department_id = fields.Int(allow_none=True)
    is_active = fields.Boolean()


class SystemSettingsUpdateSchema(Schema):
    settings = fields.Dict(keys=fields.Str(), values=fields.Str(), required=True)


def validate_payload(schema_cls: type[Schema], raw_data: dict) -> tuple[dict | None, dict | None]:
    try:
        cleaned = schema_cls().load(raw_data)
        return cleaned, None
    except ValidationError as err:
        return None, {"error": "Validation failed.", "fields": err.messages}

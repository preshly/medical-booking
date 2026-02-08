
import logging
import json
import uuid
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))

EVENT_SOURCE = 'medical-clinic-booking'

DISCOUNT_PERCENTAGE = 12

SERVICES_CATALOGUE = {
    'Male': [
        {'service_id': 'M001', 'name': 'General Consultation', 'price': 500},
        {'service_id': 'M002', 'name': 'Cardiac & Lipid Consultation', 'price': 600},
        {'service_id': 'M003', 'name': 'Prostate Screening', 'price': 1000},
        {'service_id': 'M004', 'name': 'Liver & Kidney Checkup', 'price': 1500},
        {'service_id': 'M005', 'name': 'Infection Screen', 'price': 1200},
    ],
    'Female': [
        {'service_id': 'F001', 'name': 'General Consultation', 'price': 500},
        {'service_id': 'F002', 'name': 'Blood Panel', 'price': 600},
        {'service_id': 'F003', 'name': 'Gynaecology Consultation', 'price': 900},
        {'service_id': 'F004', 'name': 'Full Body Checkup', 'price': 1400},
        {'service_id': 'F005', 'name': 'Clinical Diagnostics', 'price': 1200},
    ]
}


PATIENT_VALIDATED_EVENT = 'PatientValidated'
VALIDATION_FAILED_EVENT = 'PatientValidationFailed'

PRICING_CALCULATED_EVENT = 'PricingCalculated'
PRICING_FAILED_EVENT = 'PricingFailed'

DISCOUNT_RESERVED_EVENT = 'DiscountReserved'
DISCOUNT_DENIED_EVENT = 'DiscountDenied'
DISCOUNT_SKIPPED_EVENT = 'DiscountSkipped'

BOOKING_CONFIRMED_EVENT = 'BookingConfirmed'
BOOKING_FAILED_EVENT = 'BookingFailed'

DISCOUNT_COMPENSATED_EVENT = 'DiscountCompensated'


def now_ist() -> datetime:
    """
    Returns the current time in IST timezone.
    """
    return datetime.now(IST)


def today_ist_date_str() -> str:
    """
    Returns YYYY-MM-DD format in string.
    """
    return now_ist().strftime('%Y-%m-%d')


def is_birthday_today(dob_str: str) -> bool:
    """
    Checks if the given date of birth (YYYY-MM-DD) is today.
    """
    try:
        dob = datetime.strptime(dob_str, '%Y-%m-%d').date()
        today = now_ist().date()
        return dob.month == today.month and dob.day == today.day
    except (ValueError, TypeError):
        return False


def get_logger(name: str) -> logging.Logger:
    """
    Returns a logger.
    """
    logger = logging.getLogger(name)
    logger.setLevel(logging.DEBUG)
    if not logger.hasHandlers():
        handler = logging.StreamHandler()
        formatter = logging.Formatter('%(message)s')
        handler.setFormatter(formatter)
    return logger

def log_event(logger: logging.Logger, level: str, booking_id: str, step: str, message: str, extra: dict = None) -> None:
    """
    Logs the event.
    """
    payload = {
        "timestamp": datetime.now(IST).isoformat(),
        "level": level,
        "booking_id": booking_id,
        "saga_step": step,
        "message": message,
    }
    if extra:
        payload['details'] = extra
    logger.info(json.dumps(payload))


def build_event(detail_type: str, booking_id: str, detail: dict) -> dict:
    """
    Builds an event for EventBridge.
    """
    event = {
        "Source": EVENT_SOURCE,
        "DetailType": detail_type,
        "Detail": json.dumps({
            "booking_id": booking_id,
            **detail
        })
    }
    return event


def generate_booking_id() -> str:
    """
    Generates a unique booking ID.
    """
    return str(uuid.uuid4())


def api_response(status_code: int, body: dict) -> dict:
    """
        Returns a standard API response.
    """
    return {
        'statusCode': status_code,
        'headers': {
            'Content-Type': 'application/json'
        },
        'body': json.dumps(body)
    }


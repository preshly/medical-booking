"""
Booking client - Terminal

Usage:
    python book_client.py

Environment variables:
    API_BASE_URL - API Gateway URL

Flow:
    1. Get name, gender, DOB
    2. Display available services
    3. Let user select 1+ services
    4. POST /booking -> recieve booking id
    5. Poll GET /booking/{id}/status until terminal state
    6. Print final status

"""

import os
import sys
import time
import requests
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

API_BASE_URL = os.getenv('API_BASE_URL', '')
POLL_INTERVAL_SECONDS = 5
POLL_TIMEOUT_SECONDS = 30

# Mirroring the backed service catalogue (for local display only)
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

TERMINAL_STATES = ['Confirmed' , 'DiscountDenied', 'BookingFailed', 'Compensated', 'ValidationFailed', 'PricingFailed']


def main():
    print_banner()

    name = prompt_name()
    gender = prompt_gender()
    dob = prompt_dob()

    services = SERVICES_CATALOGUE[gender]
    print_services(services)

    selected_ids = prompt_services_selection(services)

    selected_services = [s for s in services if s['service_id'] in selected_ids]
    base_total = sum(s['price'] for s in selected_services)
    print_order_summary(name, gender, dob, selected_services, base_total)

    if not confirm('Submit booking? (y/n): '):
        print('Booking cancelled.')
        sys.exit(0)

    booking_id = submit_booking(name, gender, dob, selected_ids)
    if booking_id is None:
        sys.exit(1)

    print(f'Booking submitted successfully. Booking ID: {booking_id}')
    print('Waiting for processing...')

    poll_status_and_display(booking_id)


def prompt_name() -> str:
    while True:
        name = input('Patient name: ').strip()
        if name:
            return name
        print('Name cannot be empty. Please try again.')


def prompt_gender() -> str:
    while True:
        gender = input('Gender (M/F): ').strip().upper()
        if gender in ['M', 'MALE']:
            return 'Male'
        if gender in ['F', 'FEMALE']:
            return 'Female'
        print('Please enter M or F.')


def prompt_dob() -> str:
    while True:
        dob_str = input('Date of Birth (YYYY-MM-DD): ').strip()
        try:
            datetime.strptime(dob_str, '%Y-%m-%d')
            return dob_str
        except ValueError:
            print('Invalid date. Please use YYYY-MM-DD.')


def prompt_services_selection(services: list) -> list:
    valid_indices = set(range(1, len(services) + 1))
    while True:
        selection = input('\n Select services by numbers (comma separated, e.g., 1,3): ').strip()

        try:
            chosen = [int(x.strip()) for x in selection.split(',')]
        except ValueError:
            print('Invalid selection. Please enter numbers separated by commas corresponding to the services.')
            continue
        if not chosen or not set(chosen).issubset(valid_indices):
            print(f'Please chose from {sorted(valid_indices)}.')
            continue
        return [services[i - 1]['service_id'] for i in chosen]


def confirm(prompt_msg: str) -> bool:
    user_confirmation = input(prompt_msg).strip().lower()
    return user_confirmation in ['y', 'yes']


def print_banner():
    print('===============================================')
    print('   Medical Booking Terminal Client')
    print('===============================================')
    print('Fill in the details below to get started.\n')


def print_services(services):
    print('\nAvailable Services:')
    for id, service in enumerate(services, start=1):
        print(f"  {id}. {service['name']} - ₹{service['price']}")
    print()


def print_order_summary(name, gender, dob, selected_services, base_total):
    print('\n' + '-' * 60)
    print('Order Summary:')
    print('-' * 15)
    print(f'Patient Name: {name}')
    print(f'Gender: {gender}')
    print(f'Date of Birth: {dob}')
    for service in selected_services:
        print(f"  - {service['name']} : ₹{service['price']}")
    print(f'\nBase Total: ₹{base_total}\n')
    print('Discounts will be applied during processing.')
    print('-' * 60 + '\n')


def submit_booking(name: str, gender: str, dob: str, selected_service_ids: list) -> str:
    url = f'{API_BASE_URL}/bookings'
    payload = {
        'name': name,
        'gender': gender,
        'date_of_birth': dob,
        'selected_service_ids': selected_service_ids,
    }
    try:
        response = requests.post(
            url,
            json=payload)
    except requests.RequestException as e:
        print(f'Error submitting booking: {e}')
        return None

    try:
        data = response.json()
    except Exception:
        print(f'Invalid response from server. {response.status_code}')
        return None

    if response.status_code == 202:
        return data.get('booking_id')

    print(f'Booking failed: {response.status_code}')
    print(data.get('error', ''))

    if 'details' in data:
        print('Details:')
        for err in data['details']:
            print(f" - {err}")
    return None


def poll_status_and_display(booking_id: str):
    seen_statuses = set()
    start_time = time.time()

    while True:
        elapsed = time.time() - start_time
        if elapsed > POLL_TIMEOUT_SECONDS:
            print('Polling timed out. Please check your booking status later.')
            break

        data = poll_status(booking_id)
        if data is None:
            time.sleep(POLL_INTERVAL_SECONDS)
            continue

        current = data.get('status', 'unknown')
        if current not in seen_statuses:
            seen_statuses.add(current)
            print_status_update(current, data)

        if current in TERMINAL_STATES:
            print_final_outcome(current, data)
            break

        time.sleep(POLL_INTERVAL_SECONDS)


def poll_status(booking_id: str) -> dict:
    url = f'{API_BASE_URL}/bookings/{booking_id}/status'
    try:
        response = requests.get(url)
        return response.json()
    except Exception:
        return None


def print_status_update(status: str, data: dict):
    if status == 'PricingDone':
        print(f' Base price: ₹{data.get("base_price", "-")}')
        eligible = data.get('discount_eligible', False)
        print(f' R1 Eligible: {"Yes" if eligible else "No"}')

        if eligible:
            print(f' Discount: ₹{data.get("discount_amount", "-")} (12%)')


def print_final_outcome(status: str, data: dict):
    print('\n' + '-' * 60)

    if status == 'Confirmed':
        print(' Booking Confirmed!')
        print(f' Reference ID: {data.get("reference_id", "-")}')
        print(f' Base Price: ₹{data.get("base_price", "-")}')
        print(f' Discount: ₹{data.get("discount_amount", 0)}')
        print(f' Final Price: ₹{data.get("final_price", "-")}')

    elif status == 'DiscountDenied':
        print(' Booking Rejected - Discount Quota Exceeded')
        print(' Daily discount quota reached. Please try again tomorrow.')

    elif status == 'Compensated':
        print(' Booking Failed (compensated)')
        print(' Downstream service unavailable.')
        print(' Discount slot has been returned to the pool')

    elif status == 'ValidationFailed':
        print(' Booking Failed - Validation Error')

    else:
        print(f' Terminal state: {status}')

    trail = data.get('audit_trail', [])
    if trail:
        print('\n----Audit trail----')
        for event in trail:
            ts = event.get('timestamp', '-')
            step = event.get('step', '-')
            st = event.get('status', '-')
            print(f' [{ts}] {step} - {st}')

    print('-' * 60 + '\n')


if __name__ == '__main__':
    main()


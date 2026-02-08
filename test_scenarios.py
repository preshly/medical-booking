
# Test Scenrios

# Scenario 1
"""
## Successful Discount Reservation

Inputs:
    - name: Priya Sharma
    - gender: Female
    - date_of_birth: 1990-02-08
    - selected_service_ids: [F003, F004]

Expected Final Status: Confirmed

"""

# Scenario 2
"""
## Failure - Daily Discount Quota Exhausted

Inputs:
    - name: Rahul Verma
    - gender: Male
    - date_of_birth: 1985-07-15
    - selected_service_ids: [M002, M004]

Expected Final Status: DiscountDenied

"""

# Scenario 3
"""
## Failure - Booking fails after discount reservation - triggers compensation (No compensation: base price < 1000 and not female birthday)

Inputs:
    - name: Anjali Mehta
    - gender: Female
    - date_of_birth: 1992-11-20
    - selected_service_ids: [F003]

Expected Final Status: BookingFailed

"""

# Scenario 4
"""
## Failure - Booking fails after discount reservation - triggers compensation (Discount quota rollback)

Inputs:
    - name: Prajal Singh
    - gender: Female
    - date_of_birth: 1991-12-20
    - selected_service_ids: [F005]

Expected Final Status: Compensated (Discount reservation rolled back)

"""


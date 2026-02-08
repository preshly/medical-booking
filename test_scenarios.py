
# Test Scenrios

# Scenario 1
"""
## Successful Discount Reservation

A female customer books services on her birthday, using the R1 discount rule that offers a discount of 12% for female customers on their birthday. The application reserves a discount quota slot successfully.

Inputs:
    - name: Priya Sharma
    - gender: Female
    - date_of_birth: 1990-02-08
    - selected_service_ids: [F003, F004]

Expected Final Status: Confirmed

Event Flow:

1. BookingInitiated
2. Validated (Input validation passed)
3. PricingDone (Base price calculated)
4. DiscountReserved (12% discount, quota slot reserved)
5. Confirmed (Final booking confirmed with reference ID)

"""

# Scenario 2
"""
## Failure - Daily Discount Quota Exhausted

The customer is a male, and the base price of the services is more than ₹1000. He is eligible for R1 discount but is unable to book as the quota has been exhausted.

Inputs:
    - name: Rahul Verma
    - gender: Male
    - date_of_birth: 1985-07-15
    - selected_service_ids: [M002, M004]

Expected Final Status: DiscountDenied

Event Flow:

1. BookingInitiated
2. Validated (Input validation passed)
3. PricingDone (Base price calculated: > ₹1000)
4. DiscountDenied (R1 eligible but quota exhausted)
    [Booking Rejected - No further processing]

"""

# Scenario 3
"""
## Failure - Booking fails - triggers compensation (No compensation: base price < 1000 and not female birthday)

A female customer books a low-value service (< ₹1000) on a non-birthday date. This booking is NOT eligible for R1 discount. The booking processing is failing due to a service error, and no compensation is needed as there is no quota reserved.

Inputs:
    - name: Anjali Mehta
    - gender: Female
    - date_of_birth: 1992-11-20
    - selected_service_ids: [F003]

Expected Final Status: BookingFailed

Event Flow:

1. BookingInitiated
2. Validated (Input validation passed)
3. PricingDone (Base price calculated: < ₹1000)
4. DiscountSkipped (R1 not eligible, no quota needed)
5. BookingFailed (Downstream service error)
   [No Compensation - Quota never reserved]

"""

# Scenario 4
"""
## Failure - Booking fails after discount reservation - triggers compensation (Discount quota rollback)

Need textbook: A female customer attempts to book a high value service (> ₹1000). The quota reservation is successful until the booking process fails. As a result, the compensating action rolls back the quota reservation.

Inputs:
    - name: Prajal Singh
    - gender: Female
    - date_of_birth: 1991-12-20
    - selected_service_ids: [F005]

Expected Final Status: Compensated (Discount reservation rolled back)

Event Flow:

1. BookingInitiated
2. Validated (Input validation passed)
3. PricingDone (Base price calculated: > ₹1000)
4. DiscountReserved (12% discount, quota slot reserved)
5. BookingFailed (Downstream service error)
6. Compensated (Quota rollback executed)
   [Terminal State: FAILED with compensation completed]

"""


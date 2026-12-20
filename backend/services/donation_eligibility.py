def check_donation_eligibility(
    surplus,
    minutes_to_cutoff,
    is_safe,
    is_verified,
    minutes_required
):

    if minutes_to_cutoff <= 0:
        return "EXPIRED"

    if not is_safe:
        return "UNSAFE"

    if not is_verified:
        return "VERIFICATION_REQUIRED"

    if surplus <= 0:
        return "NO_SURPLUS"

    if minutes_to_cutoff <= minutes_required:
        return "INSUFFICIENT_TIME"

    return "ELIGIBLE"


if __name__ == "__main__":

    result = check_donation_eligibility(
        surplus=20,
        minutes_to_cutoff=80,
        is_safe=True,
        is_verified=True,
        minutes_required=45
    )

    print("Donation Status:", result)
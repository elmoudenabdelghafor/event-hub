import time


class Simulator:
    def charge(self, attempt):
        if attempt.mode == "timeout":
            # The response arrives after Booking's timeout. The charge can still commit.
            time.sleep(2)
            return "paid"
        return {"success": "paid", "decline": "declined", "5xx": "error"}[attempt.mode]


import sys

sys.path.insert(0, "src")

from curiousee_scheduler.auth import get_credentials

credentials = get_credentials()

print("OAuth authorization successful.")
print(f"Credentials valid: {credentials.valid}")

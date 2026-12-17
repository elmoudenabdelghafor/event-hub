"""Operator-only platform administrator provisioning."""
from getpass import getpass

from .provider import Credentials, provision

if __name__ == "__main__":
    credentials = Credentials(email=input("Email: ").strip(),
                              password=getpass("Password (10+ characters): "))
    print("Created platform administrator", provision(credentials, "platform_admin"))

<p align="center">
  <img src="docs/eventhub-banner.svg" width="100%" alt="EventHub — From event discovery to QR check-in">
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> &nbsp; · &nbsp;
  <a href="docs/booking-demo.webm">Watch the demo</a> &nbsp; · &nbsp;
  <a href="#architecture">Architecture</a> &nbsp; · &nbsp;
  <a href="docs/EventHub.pdf">Project report</a>
</p>

**One attendee account, many independent organizers.** Discover events in Morocco, reserve tickets in MAD and show a QR code at the door. Each organizer manages its own listings, staff, sales and refund rules.

## Quick start

Start Docker Desktop with Linux containers. You’ll need Docker Compose v2 and Python 3.11 or later.

```sh
git clone https://github.com/elmoudenabdelghafor/event-hub.git
cd event-hub
python scripts/local.py up
python scripts/local.py seed
```

Open **[EventHub on localhost](http://localhost:5173)** to browse 13 sample events from two organizers. The first launch generates local credentials in `.env`. Run the seed command only against a local demo.

> **Local demo** · Payments, email and SMS are simulated by default. No real money moves.

## Try a ticket from both sides

1. **Buy a ticket.** Sign up as an attendee, open an event and choose **Get tickets**. You have ten minutes to complete the simulated payment.
2. **Get the QR code.** Choose the successful payment option, then open **My tickets**. Copy the code or download the ticket PDF.
3. **Work the door.** In a separate browser session, sign in as the event’s organizer. Open **Check-in** and paste the code. Try it twice to see how EventHub rejects a second admission.

Both local organizers use `DEMO_ADMIN_PASSWORD` from your `.env` file.

| Organizer | Sign in as | Attendee cancellation |
| --- | --- | --- |
| Rabat Live | `rabat@example.com` | Full refund |
| Casa Arts | `casa@example.com` | No refund |

To publish your own event, [create a platform administrator](docs/local-guide.md#identity-and-tenant-onboarding) who can approve organizer drafts.

## Architecture

[![EventHub architecture showing the React application, FastAPI gateway, five Python services, data stores, messaging, monitoring and delivery tools](docs/EventHub-Tech-Stack.png)](docs/EventHub-Tech-Stack.pdf)

[Open the full-size diagram](docs/EventHub-Tech-Stack.png) · [Vector SVG](docs/EventHub-Tech-Stack.svg) · [PDF](docs/EventHub-Tech-Stack.pdf)

**What happens when two people try to buy the last ticket?** Booking checks availability and reserves the seat in one database operation. Only one buyer gets the hold. If the hold expires, the seat becomes available again. A successful payment triggers QR and PDF generation, while notifications and sales reports update asynchronously.

Follow a purchase through [Jaeger](http://localhost:16686), inspect the [API](http://localhost:8000/docs) or check the [Grafana dashboard](http://localhost:13000/d/eventhub).

## Developer guide

| Task | Command |
| --- | --- |
| Check the running stack | `python scripts/local.py smoke` |
| Install test dependencies in a virtual environment | `python -m pip install -r requirements-dev.txt` |
| Run backend tests | `python scripts/checks.py test` |
| Stop the stack and keep local data | `python scripts/local.py down` |

- **[Local guide](docs/local-guide.md)** · Setup, troubleshooting, role walkthroughs and demo commands
- **[System design](docs/adr/)** · Architecture decisions, [event contracts](docs/catalog.md) and [recovery procedures](docs/operations.md)
- **[Validation](docs/evidence.md)** · [Test results](docs/test-results.md), [load measurements](docs/load-results.json) and a [booking trace](docs/trace.png)
- **[Project report](docs/EventHub.pdf)** · [Editable LaTeX project](docs/EventHub-LaTeX.zip), [implementation plan](docs/plan.md) and [assessment checklist](docs/checklist.txt)

---

**EL MOUDEN Abdelghafor** · INPT Rabat · INE3 SUD Cloud & IoT · Cloud Application Development

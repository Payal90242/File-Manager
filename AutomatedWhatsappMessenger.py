import csv
from datetime import datetime
import os
import random
import time
import pywhatkit as kit
import schedule


class WhatsAppAutomator:
    def __init__(self, log_file: str = "delivery_log.csv", wait_time: int = 15):
        self.log_file = log_file
        self.wait_time = wait_time
        self._init_log()

    def _init_log(self) -> None:
        if not os.path.exists(self.log_file):
            with open(self.log_file, mode="w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["timestamp", "recipient", "type", "status", "details"])

    def _log(self, recipient: str, msg_type: str, status: str, details: str = "") -> None:
        with open(self.log_file, mode="a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                datetime.now().isoformat(timespec="seconds"),
                recipient,
                msg_type,
                status,
                details,
            ])

    def send_text(self, phone: str, message: str, retries: int = 2) -> bool:
        """Send an instant text message with retry support."""
        for attempt in range(1, retries + 1):
            try:
                kit.sendwhatmsg_instantly(
                    phone_no=phone,
                    message=message,
                    wait_time=self.wait_time,
                    tab_close=True,
                    close_time=3,
                )
                self._log(phone, "text", "SENT", f"Attempt {attempt}")
                print(f"[SENT] Text delivered to {phone}")
                return True
            except Exception as exc:
                print(f"[WARN] Attempt {attempt} failed for {phone}: {exc}")
                time.sleep(5)

        self._log(phone, "text", "FAILED", "Max retries exceeded")
        return False

    def send_media(self, phone: str, image_path: str, caption: str = "") -> bool:
        """Send an image attachment with an optional caption."""
        if not os.path.exists(image_path):
            self._log(phone, "media", "FAILED", f"Missing file: {image_path}")
            raise FileNotFoundError(f"Attachment not found: {image_path}")

        try:
            kit.sendwhats_image(
                receiver=phone,
                img_path=image_path,
                caption=caption,
                wait_time=self.wait_time,
                tab_close=True,
                close_time=3,
            )
            self._log(phone, "media", "SENT", os.path.basename(image_path))
            print(f"[SENT] Media delivered to {phone}")
            return True
        except Exception as exc:
            self._log(phone, "media", "FAILED", str(exc))
            print(f"[ERROR] Media failed for {phone}: {exc}")
            return False

    def send_bulk(
        self,
        recipients: list[dict],
        template: str,
        image_path: str | None = None,
        min_delay: int = 8,
        max_delay: int = 18,
    ) -> dict:
        """Dispatch personalized messages/media across a contact list."""
        summary = {"sent": 0, "failed": 0}

        for index, contact in enumerate(recipients):
            phone = contact["phone"]
            personalized_msg = template.format(**contact)

            if image_path:
                ok = self.send_media(phone, image_path, caption=personalized_msg)
            else:
                ok = self.send_text(phone, personalized_msg)

            if ok:
                summary["sent"] += 1
            else:
                summary["failed"] += 1

            # Randomized cooldown between messages to reduce spam-flag risk
            if index < len(recipients) - 1:
                cooldown = random.randint(min_delay, max_delay)
                print(f"Waiting {cooldown}s before next recipient...")
                time.sleep(cooldown)

        return summary

    def schedule_task(self, run_at: str, task_fn, *args, **kwargs) -> None:
        """Schedule a single or bulk dispatch at a specific 'HH:MM' 24-hour time."""
        def job():
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Running scheduled dispatch...")
            task_fn(*args, **kwargs)
            return schedule.CancelJob  # Run once and remove from queue

        schedule.every().day.at(run_at).do(job)
        print(f"[QUEUED] Task scheduled for {run_at}")


if __name__ == "__main__":
    bot = WhatsAppAutomator(wait_time=15)

    # 1. Individual reminder scheduled for a specific time (24-hour HH:MM)
    bot.schedule_task(
        "20:30",
        bot.send_text,
        phone="+919876543210",
        message="Reminder: Project review meeting starts in 15 minutes.",
    )

    # 2. Bulk recipient group with dynamic placeholders
    client_list = [
        {"name": "Aarav", "phone": "+919876543211", "invoice": "INV-104"},
        {"name": "Diya", "phone": "+919876543212", "invoice": "INV-105"},
    ]
    msg_template = "Hello {name}, your invoice {invoice} is ready. Thank you!"

    bot.schedule_task(
        "20:35",
        bot.send_bulk,
        recipients=client_list,
        template=msg_template,
        image_path=None,  # Pass e.g. "banner.png" to attach an image
    )

    print("Scheduler running. Press Ctrl+C to stop.")
    while True:
        schedule.run_pending()
        time.sleep(1)

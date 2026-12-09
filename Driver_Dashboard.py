"""Driver dashboard (tkinter only), connected to MySQL through database.py.

Use in the app:      DriverDashboard(master, user_dict, on_logout)
                     master must have a .db attribute (Login.py's App has one).
Run on its own:      python Driver_Dashboard.py [driver email]
                     (MySQL must be running and a driver account must exist)
"""

import datetime
import sys
import tkinter as tk

import pymysql

from theme import (
    BORDER, ERROR, FIELD_BG, FONT, GOLD, MUTED, NAVY, PAGE_BG, SUCCESS, WHITE,
    DashboardBase, card, ghost_button, gold_button, info_row, label, stat_row,
    table,
)

POLL_MS = 5000          # how often the Ride Requests page looks for new bookings

VERIFICATION = {
    "Approved": "Approved by admin",
    "Pending": "Pending review",
    "Suspended": "Suspended by admin",
}


def day_label(when):
    """'Today', 'Yesterday' or '28 Nov 2026' for a date from the database."""
    day = when.date() if hasattr(when, "date") else when
    delta = (datetime.date.today() - day).days
    if delta == 0:
        return "Today"
    if delta == 1:
        return "Yesterday"
    return day.strftime("%d %b %Y")


class DriverDashboard(DashboardBase):
    ROLE_TITLE = "Driver"
    PAGES = [
        ("Dashboard", "page_home"),
        ("Ride Requests", "page_requests"),
        ("My Trips", "page_trips"),
        ("Earnings", "page_earnings"),
        ("Vehicle", "page_vehicle"),
    ]

    def __init__(self, master, user, on_logout):
        self.db = getattr(master, "db", None)      # Login.py's App owns the database
        self.driver_id = user.get("id")
        self.online = False
        self.error = ""                 # last database problem, shown on the page
        self.failed = False
        self.flash = ""                 # one-time message shown on the next page
        self.poll_job = None
        self.declined = set()           # ride ids this driver declined (this session)

        # Everything below is loaded from MySQL, nothing is made up.
        # A ride is a dict with the columns of nova_rides plus customer_name.
        self.active = None              # the ride this driver is doing now
        self.requests = []              # booked rides waiting for a driver
        self.trips = []                 # this driver's completed rides
        self.week = self.make_week({})  # [(day name, earnings)] for 7 days
        self.account_status = user.get("status")
        super().__init__(master, user, on_logout)

        self.status_btn = tk.Button(
            self.header_right, command=self.toggle_online, relief="flat",
            cursor="hand2", font=(FONT, 10, "bold"), padx=16, pady=5)
        self.status_btn.pack(side="right", padx=(0, 18))
        self.style_status()
        self.bind("<Destroy>", self.on_destroy)

    # ------------------------------------------------------------ database
    def db_call(self, name, *args):
        """Run Database.<name>(...). A MySQL error becomes a message, not a crash.
        Returns the result, or None when it failed (self.failed is then True)."""
        self.failed = False
        if self.db is None or self.driver_id is None:
            self.failed = True
            self.error = "No database connection. Start the app from Login.py."
            return None
        try:
            return getattr(self.db, name)(*args)
        except pymysql.MySQLError as e:
            self.failed = True
            self.error = f"Database error: {e}"
            return None

    def load_active(self):
        found = self.db_call("active_ride", self.driver_id)
        if not self.failed:
            self.active = found

    def load_requests(self):
        rows = self.db_call("open_requests")
        if not self.failed:
            self.requests = [r for r in rows if r["id"] not in self.declined]

    def load_trips(self):
        rows = self.db_call("driver_completed", self.driver_id)
        if not self.failed:
            self.trips = rows

    def load_week(self):
        earned = self.db_call("driver_week", self.driver_id)
        if not self.failed:
            self.week = self.make_week(earned)

    def load_status(self):
        status = self.db_call("user_status", self.driver_id)
        if not self.failed and status:
            self.account_status = status

    def make_week(self, earned):
        """Last 7 days, oldest first: [(day name, rupees earned)]."""
        today = datetime.date.today()
        days = [today - datetime.timedelta(days=n) for n in range(6, -1, -1)]
        return [(d.strftime("%a"), earned.get(d, 0)) for d in days]

    def take_flash(self):
        text, self.flash = self.flash, ""
        return text

    # ------------------------------------------------------------ header
    def style_status(self):
        if self.online:
            self.status_btn.config(text="Online", bg=SUCCESS, fg=WHITE,
                                   activebackground=SUCCESS, activeforeground=WHITE)
        else:
            self.status_btn.config(text="Offline", bg="#9CA3AF", fg=WHITE,
                                   activebackground="#9CA3AF", activeforeground=WHITE)

    def toggle_online(self):
        # Online / Offline only decides whether this window shows ride requests.
        # It is not saved in the database, so customers are not told about it.
        self.online = not self.online
        self.style_status()
        self.show(self.current)             # going online reloads the requests

    # ------------------------------------------------------------ polling
    def show(self, name):
        if self.poll_job is not None:
            self.after_cancel(self.poll_job)
            self.poll_job = None
        super().show(name)

    def poll_requests(self):
        """While on Ride Requests, rebuild the page if the bookings changed."""
        self.poll_job = None
        if self.current != "Ride Requests" or not self.online:
            return
        self.error = ""
        rows = self.db_call("open_requests")
        if not self.failed:
            ids = [r["id"] for r in rows if r["id"] not in self.declined]
            if ids != [r["id"] for r in self.requests]:
                self.show("Ride Requests")
                return
        try:
            self.poll_job = self.after(POLL_MS, self.poll_requests)
        except tk.TclError:
            pass

    def on_destroy(self, event):
        if event.widget is self and self.poll_job is not None:
            try:
                self.after_cancel(self.poll_job)
            except (tk.TclError, ValueError):
                pass

    # ------------------------------------------------------------ pages
    def page_home(self, parent):
        self.error = ""
        self.load_active()
        self.load_trips()
        self.load_status()

        message = self.take_flash() or self.error
        if message:
            label(parent, message, 10, color=ERROR, bg=PAGE_BG).pack(
                anchor="w", pady=(0, 8))

        today = datetime.date.today()
        done_today = [t for t in self.trips if t["updated_at"].date() == today]
        stat_row(parent, [
            ("Today's earnings", f"Rs {sum(t['fare'] for t in done_today)}"),
            ("Trips today", len(done_today)),
            ("Status", "Online" if self.online else "Offline"),
            ("Account", self.account_status or "-"),
        ]).pack(fill="x")

        box = card(parent, "Active trip")
        box.pack(fill="x", pady=(18, 0))

        if self.active:
            a = self.active
            label(box, f"{a['customer_name']}:  {a['pickup']}  \u2192  {a['drop_off']}",
                  12, True).pack(anchor="w")
            label(box, f"Fare: Rs {a['fare']}", 10, color=MUTED).pack(
                anchor="w", pady=(2, 12))
            gold_button(box, "Complete Trip", self.complete).pack(anchor="w")
        else:
            label(box, "No active trip. Go online and accept a ride request.",
                  11, color=MUTED).pack(anchor="w")
            gold_button(box, "View requests",
                        lambda: self.show("Ride Requests")).pack(
                anchor="w", pady=(12, 0))

    def page_requests(self, parent):
        self.error = ""
        box = card(parent, "Incoming ride requests")
        box.pack(fill="both", expand=True)
        self.note = label(box, self.take_flash(), 10, color=ERROR)

        if not self.online:
            label(box, "You are offline. Press the Offline button at the top to go online.",
                  11, color=MUTED).pack(anchor="w")
        else:
            self.load_active()
            self.load_requests()
            if self.error:
                label(box, self.error, 10, color=ERROR).pack(anchor="w")
            elif not self.requests:
                label(box, "No requests right now.", 11, color=MUTED).pack(anchor="w")

            for req in self.requests:
                row = tk.Frame(box, bg=FIELD_BG, highlightthickness=1,
                               highlightbackground=BORDER, padx=14, pady=10)
                row.pack(fill="x", pady=5)

                info = tk.Frame(row, bg=FIELD_BG)
                info.pack(side="left")
                label(info, f"{req['customer_name']}   Rs {req['fare']}", 11, True,
                      bg=FIELD_BG).pack(anchor="w")
                label(info, f"{req['pickup']}  \u2192  {req['drop_off']}", 10,
                      color=MUTED, bg=FIELD_BG).pack(anchor="w")

                ghost_button(row, "Decline", lambda r=req: self.decline(r),
                             ERROR).pack(side="right", padx=(8, 0))
                gold_button(row, "Accept", lambda r=req: self.accept(r)).pack(
                    side="right")

            self.poll_job = self.after(POLL_MS, self.poll_requests)

        self.note.pack(anchor="w", pady=(8, 0))

    def page_trips(self, parent):
        self.error = ""
        self.load_trips()
        box = card(parent, "Trip history")
        box.pack(fill="both", expand=True)
        if self.error:
            label(box, self.error, 10, color=ERROR).pack(anchor="w", pady=(0, 8))
        rows = [(day_label(t["updated_at"]), t["pickup"], t["drop_off"],
                 f"Rs {t['fare']}") for t in self.trips]
        table(box, ("Date", "Pickup", "Drop-off", "Fare"), rows,
              (120, 200, 200, 100), height=14).pack(fill="both", expand=True)

    def page_earnings(self, parent):
        self.error = ""
        self.load_week()
        if self.error:
            label(parent, self.error, 10, color=ERROR, bg=PAGE_BG).pack(
                anchor="w", pady=(0, 8))
        total = sum(v for _, v in self.week)
        best = max(self.week, key=lambda d: d[1])[0] if total else "-"
        stat_row(parent, [
            ("This week", f"Rs {total}"),
            ("Best day", best),
            ("Daily average", f"Rs {total // len(self.week)}"),
        ]).pack(fill="x")

        box = card(parent, "Earnings this week")
        box.pack(fill="both", expand=True, pady=(18, 0))
        cv = tk.Canvas(box, bg=WHITE, highlightthickness=0, height=300)
        cv.pack(fill="both", expand=True)
        cv.bind("<Configure>", lambda e: self.draw_chart(cv))

    def page_vehicle(self, parent):
        self.error = ""
        self.load_status()
        if self.error:
            label(parent, self.error, 10, color=ERROR, bg=PAGE_BG).pack(
                anchor="w", pady=(0, 8))

        me = card(parent, "My details")
        me.pack(fill="x", pady=(0, 18))
        info_row(me, "Full name", self.user.get("full_name") or "-")
        info_row(me, "Email", self.user.get("identifier") or "-")
        info_row(me, "Phone", self.user.get("phone") or "-")
        info_row(me, "Account status", self.account_status or "-")

        box = card(parent, "My vehicle")
        box.pack(fill="x")
        info_row(box, "Vehicle type", self.user.get("vehicle") or "Not added yet")
        info_row(box, "Plate number", self.user.get("plate") or "Not added yet")
        info_row(box, "License number", self.user.get("license") or "Not added yet")
        info_row(box, "Verification",
                 VERIFICATION.get(self.account_status, self.account_status or "-"))

    # ------------------------------------------------------------ actions
    def accept(self, req):
        if self.active:
            return self.note.config(text="Finish your active trip first.")
        self.error = ""
        status = self.db_call("user_status", self.driver_id)
        if self.failed:
            return self.note.config(text=self.error)
        if status != "Approved":
            return self.note.config(
                text="Your account is not approved yet. Ask the admin to approve it.")

        taken = self.db_call("accept_ride", req["id"], self.driver_id)
        if self.failed:
            return self.note.config(text=self.error)
        if taken:
            self.show("Dashboard")          # the page loads the accepted ride
        else:
            self.flash = "That ride was already taken or cancelled."
            self.show("Ride Requests")      # reload without it

    def decline(self, req):
        # Nothing is saved: the ride stays Booked for the other drivers.
        self.declined.add(req["id"])
        self.show("Ride Requests")

    def complete(self):
        self.error = ""
        done = self.db_call("complete_ride", self.active["id"], self.driver_id)
        if self.failed:
            self.flash = self.error
        elif not done:
            self.flash = "This trip could not be completed. It may have been changed."
        self.show("Dashboard")

    def draw_chart(self, cv):
        cv.delete("all")
        w, h = cv.winfo_width(), cv.winfo_height()
        top = max(v for _, v in self.week) or 1      # no division by zero
        slot = (w - 40) / len(self.week)

        for i, (day, v) in enumerate(self.week):
            bar_h = (h - 70) * v / top
            x0 = 20 + i * slot + slot * 0.2
            x1 = 20 + (i + 1) * slot - slot * 0.2
            cv.create_rectangle(x0, h - 30 - bar_h, x1, h - 30, fill=GOLD, outline="")
            cv.create_text((x0 + x1) / 2, h - 14, text=day, fill=MUTED, font=(FONT, 10))
            cv.create_text((x0 + x1) / 2, h - 40 - bar_h, text=str(v),
                           fill=NAVY, font=(FONT, 9, "bold"))


if __name__ == "__main__":
    from database import Database

    try:
        database = Database()
    except pymysql.MySQLError as err:
        print("Could not connect to MySQL:", err)
        raise SystemExit(1)

    drivers = database.users("driver")
    if len(sys.argv) > 1:
        drivers = [d for d in drivers if d["identifier"] == sys.argv[1].lower()]
    if not drivers:
        print("No matching driver account. Register a driver in Login.py first.")
        database.close()
        raise SystemExit(1)

    d = drivers[0]
    me = {"id": d["id"], "full_name": d["full_name"], "identifier": d["identifier"],
          "phone": d["phone"], "role": "driver", "status": d["status"]}

    root = tk.Tk()
    root.title("Nova - Driver")
    root.geometry("1120x720")
    root.minsize(980, 640)
    root.db = database                      # the dashboard reads master.db

    def close():
        database.close()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", close)
    DriverDashboard(root, me, close).pack(fill="both", expand=True)
    root.mainloop()
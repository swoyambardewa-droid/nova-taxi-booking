"""Admin dashboard (tkinter only). Open it by logging in from Login.py."""

import tkinter as tk
from tkinter import messagebox

import pymysql

from theme import (
    ERROR, DashboardBase, card, ghost_button, gold_button,
    label, make_entry, selected_index, stat_row, table,
)

RIDE_COLUMNS = ("Ride ID", "Customer", "Driver", "Route", "Fare", "Status")
RIDE_WIDTHS = (80, 150, 150, 260, 90, 100)
REFRESH_MS = 5000   # check the database for new bookings every 5 seconds


class AdminDashboard(DashboardBase):
    ROLE_TITLE = "Admin"
    PAGES = [
        ("Overview", "page_home"),
        ("Customers", "page_customers"),
        ("Drivers", "page_drivers"),
        ("Rides", "page_rides"),
    ]

    def __init__(self, master, user, on_logout):
        self.db = master.db          # the App window owns the database
        self.customers = []
        self.drivers = []
        self.rides = []
        self.last_sig = None
        self.job = None
        super().__init__(master, user, on_logout)
        self.poll()

    # ------------------------------------------------------------ data
    def load_rides(self):
        self.rides = self.db.all_rides()

    def ride_rows(self, rides):
        return [
            (f"R-{r['id']}", r["customer_name"], r["driver_name"] or "-",
             f"{r['pickup']} \u2192 {r['drop_off']}", f"Rs {r['fare']}", r["status"])
            for r in rides
        ]

    def snapshot(self):
        rides = tuple((r["id"], r["status"], r["driver_id"])
                      for r in self.db.all_rides())
        people = (len(self.db.users("customer")),
                  tuple(u["status"] for u in self.db.users("driver")))
        return rides, people

    def poll(self):
        """Refresh Overview / Rides when someone books or a ride changes."""
        try:
            sig = self.snapshot()
            if (self.last_sig is not None and sig != self.last_sig
                    and self.current in ("Overview", "Rides")):
                self.show(self.current)
            self.last_sig = sig
        except pymysql.MySQLError:
            pass
        self.job = self.after(REFRESH_MS, self.poll)

    def destroy(self):
        if self.job:
            self.after_cancel(self.job)
        super().destroy()

    # ------------------------------------------------------------ pages
    def page_home(self, parent):
        self.load_rides()
        self.customers = self.db.users("customer")
        self.drivers = self.db.users("driver")
        revenue = sum(r["fare"] for r in self.rides if r["status"] == "Completed")
        pending = sum(1 for d in self.drivers if d["status"] == "Pending")
        booked = sum(1 for r in self.rides if r["status"] == "Booked")

        stat_row(parent, [
            ("Customers", len(self.customers)),
            ("Drivers", len(self.drivers)),
            ("Total rides", len(self.rides)),
            ("Revenue", f"Rs {revenue}"),
        ]).pack(fill="x")

        alert = card(parent)
        alert.pack(fill="x", pady=(18, 0))
        label(alert, f"{pending} driver application(s) waiting for approval.  "
                     f"{booked} ride(s) waiting for a driver.",
              11, True).pack(side="left")
        gold_button(alert, "Review drivers",
                    lambda: self.show("Drivers")).pack(side="right")

        box = card(parent, "Recent rides")
        box.pack(fill="both", expand=True, pady=(18, 0))
        table(box, RIDE_COLUMNS, self.ride_rows(self.rides[:5]), RIDE_WIDTHS,
              height=6).pack(fill="both", expand=True)

    def page_customers(self, parent):
        self.customers = self.db.users("customer")
        box = card(parent, "Customers")
        box.pack(fill="both", expand=True)

        label(box, "Search", 10, True, anchor="w").pack(fill="x")
        search = make_entry(box, width=40)
        search.pack(anchor="w", ipady=5, pady=(3, 10))

        t = table(box, ("Name", "Email", "Phone", "Status"), [],
                  (200, 240, 140, 100), height=11)
        t.pack(fill="both", expand=True)
        tree = t.tree

        def fill(_event=None):
            q = search.get().strip().lower()
            tree.delete(*tree.get_children())
            for i, c in enumerate(self.customers):
                row = (c["full_name"], c["identifier"], c["phone"] or "-", c["status"])
                if q in " ".join(row).lower():
                    tree.insert("", "end", iid=str(i), values=row)

        search.bind("<KeyRelease>", fill)
        fill()

        bottom = tk.Frame(box, bg="white")
        bottom.pack(fill="x", pady=(10, 0))
        self.msg = label(bottom, "", 10, color=ERROR)
        self.msg.pack(side="left")
        ghost_button(bottom, "Remove", lambda: self.remove_customer(tree),
                     ERROR).pack(side="right", padx=(8, 0))
        ghost_button(bottom, "Block / Unblock",
                     lambda: self.toggle_block(tree)).pack(side="right")

    def page_drivers(self, parent):
        self.drivers = self.db.users("driver")
        rows = [(d["full_name"], d["identifier"], d["phone"] or "-", d["status"])
                for d in self.drivers]
        box = card(parent, "Drivers")
        box.pack(fill="both", expand=True)
        t = table(box, ("Name", "Email", "Phone", "Status"), rows,
                  (200, 240, 140, 110), height=12)
        t.pack(fill="both", expand=True)

        bottom = tk.Frame(box, bg="white")
        bottom.pack(fill="x", pady=(10, 0))
        self.msg = label(bottom, "", 10, color=ERROR)
        self.msg.pack(side="left")
        ghost_button(bottom, "Suspend", lambda: self.set_driver(t.tree, "Suspended"),
                     ERROR).pack(side="right", padx=(8, 0))
        gold_button(bottom, "Approve",
                    lambda: self.set_driver(t.tree, "Approved")).pack(side="right")

    def page_rides(self, parent):
        self.load_rides()
        revenue = sum(r["fare"] for r in self.rides if r["status"] == "Completed")
        box = card(parent, "All rides")
        box.pack(fill="both", expand=True)
        table(box, RIDE_COLUMNS, self.ride_rows(self.rides), RIDE_WIDTHS,
              height=14).pack(fill="both", expand=True)

        bottom = tk.Frame(box, bg="white")
        bottom.pack(fill="x", pady=(10, 0))
        label(bottom, f"Revenue from completed rides: Rs {revenue}", 11,
              True).pack(side="left")
        ghost_button(bottom, "Refresh",
                     lambda: self.show("Rides")).pack(side="right")

    # ------------------------------------------------------------ actions
    def toggle_block(self, tree):
        i = selected_index(tree)
        if i is None:
            return self.msg.config(text="Select a customer first.")
        c = self.customers[i]
        status = "Blocked" if c["status"] == "Active" else "Active"
        try:
            self.db.set_user_status(c["id"], status)
        except pymysql.MySQLError as e:
            return self.msg.config(text=f"Database error: {e}")
        self.show("Customers")

    def remove_customer(self, tree):
        i = selected_index(tree)
        if i is None:
            return self.msg.config(text="Select a customer first.")
        c = self.customers[i]
        if not messagebox.askyesno(
                "Remove customer",
                f"Remove {c['full_name']}?\nTheir booked rides will be cancelled."):
            return
        try:
            self.db.delete_user(c["id"])
        except pymysql.MySQLError as e:
            return self.msg.config(text=f"Database error: {e}")
        self.show("Customers")

    def set_driver(self, tree, status):
        i = selected_index(tree)
        if i is None:
            return self.msg.config(text="Select a driver first.")
        try:
            self.db.set_user_status(self.drivers[i]["id"], status)
        except pymysql.MySQLError as e:
            return self.msg.config(text=f"Database error: {e}")
        self.show("Drivers")
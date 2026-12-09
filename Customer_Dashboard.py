"""Customer dashboard (tkinter only). Open it by logging in from Login.py."""

import tkinter as tk

import pymysql

from map_view import MapView
from theme import (
    ERROR, GOLD, GOLD_HOVER, NAVY, SUCCESS, FONT,
    DashboardBase, card, form_field, ghost_button, gold_button, info_row,
    label, selected_index, stat_row, table,
)

COLUMNS = ("Ride ID", "Date", "Pickup", "Drop-off", "Vehicle", "Fare", "Status")
WIDTHS = (80, 80, 170, 170, 80, 90, 100)
REFRESH_MS = 5000   # check the database for ride updates every 5 seconds


class CustomerDashboard(DashboardBase):
    ROLE_TITLE = "Customer"
    PAGES = [
        ("Home", "page_home"),
        ("Book a Ride", "page_book"),
        ("My Rides", "page_rides"),
        ("Profile", "page_profile"),
    ]
    RATES = {"Bike": (40, 20), "Car": (100, 45)}   # (base fare, per km) in Rs

    def __init__(self, master, user, on_logout):
        self.db = master.db          # the App window owns the database
        self.rides = []
        self.last_sig = None
        self.job = None
        super().__init__(master, user, on_logout)
        self.poll()

    # ------------------------------------------------------------ data
    def load_rides(self):
        self.rides = self.db.customer_rides(self.user["id"])

    def ride_rows(self, rides):
        return [
            (f"R-{r['id']}", r["created_at"].strftime("%d %b"), r["pickup"],
             r["drop_off"], r["vehicle"], f"Rs {r['fare']}", r["status"])
            for r in rides
        ]

    def poll(self):
        """Refresh Home / My Rides when a driver accepts or completes a ride."""
        try:
            sig = tuple((r["id"], r["status"])
                        for r in self.db.customer_rides(self.user["id"]))
            if (self.last_sig is not None and sig != self.last_sig
                    and self.current in ("Home", "My Rides")):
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
        done = [r for r in self.rides if r["status"] == "Completed"]
        stat_row(parent, [
            ("Total rides", len(self.rides)),
            ("Completed", len(done)),
            ("Total spent", f"Rs {sum(r['fare'] for r in done)}"),
        ]).pack(fill="x")

        box = card(parent, "Recent rides")
        box.pack(fill="both", expand=True, pady=(18, 0))
        table(box, COLUMNS, self.ride_rows(self.rides[:5]), WIDTHS,
              height=6).pack(fill="both", expand=True)
        gold_button(box, "Book a new ride",
                    lambda: self.show("Book a Ride")).pack(anchor="e", pady=(12, 0))

    def page_book(self, parent):
        wrap = tk.Frame(parent, bg=parent.cget("bg"))
        wrap.pack(fill="both", expand=True)

        box = card(wrap, "Where to?")
        box.pack(side="left", anchor="n")
        inner = tk.Frame(box, bg="white", width=420)
        inner.pack()

        self.pickup = form_field(inner, "Pickup location")
        self.drop = form_field(inner, "Drop-off location")
        self.km = form_field(inner, "Distance (km)")

        label(inner, "Vehicle", 10, True, anchor="w").pack(fill="x", pady=(12, 3))
        self.vehicle = tk.StringVar(value="Bike")
        bar = tk.Frame(inner, bg="white")
        bar.pack(fill="x")
        for v in self.RATES:
            tk.Radiobutton(
                bar, text=v, variable=self.vehicle, value=v, indicatoron=0,
                width=12, pady=6, bg="#EEF1F6", fg=NAVY, selectcolor=GOLD,
                activebackground=GOLD_HOVER, relief="flat",
                font=(FONT, 10, "bold"), command=self.update_fare,
            ).pack(side="left", padx=(0, 6))

        self.fare_lbl = label(inner, "Estimated fare: -", 12, True, anchor="w")
        self.fare_lbl.pack(fill="x", pady=(16, 0))
        self.msg = label(inner, "", 10, color=ERROR, anchor="w",
                         wraplength=400, justify="left")
        self.msg.pack(fill="x", pady=(6, 6))
        gold_button(inner, "Book Ride", self.book).pack(fill="x")

        self.km.bind("<KeyRelease>", lambda e: self.update_fare())

        # street map: click to set pickup (A) and drop-off (B)
        self.map = MapView(wrap, on_change=self.map_changed)
        self.map.pack(side="left", fill="both", expand=True, padx=(18, 0))

    def page_rides(self, parent):
        self.load_rides()
        box = card(parent, "Ride history")
        box.pack(fill="both", expand=True)
        t = table(box, COLUMNS, self.ride_rows(self.rides), WIDTHS, height=12)
        t.pack(fill="both", expand=True)

        bottom = tk.Frame(box, bg="white")
        bottom.pack(fill="x", pady=(10, 0))
        self.msg = label(bottom, "", 10, color=ERROR)
        self.msg.pack(side="left")
        ghost_button(bottom, "Cancel selected ride",
                     lambda: self.cancel(t.tree), ERROR).pack(side="right")

    def page_profile(self, parent):
        box = card(parent, "My profile")
        box.pack(anchor="nw", fill="x")
        info_row(box, "Full name", self.user.get("full_name", "-"))
        info_row(box, "Email", self.user.get("identifier", "-"))
        info_row(box, "Phone", self.user.get("phone") or "-")
        info_row(box, "Account type", "Customer")

    # ------------------------------------------------------------ actions
    def map_changed(self, pickup, drop, km):
        for entry, p in ((self.pickup, pickup), (self.drop, drop)):
            entry.delete(0, "end")
            if p:
                entry.insert(0, f"Pinned ({p[0]:.4f}, {p[1]:.4f})")
        self.km.delete(0, "end")
        if km is not None:
            self.km.insert(0, f"{km:.1f}")
        self.update_fare()

    def fare(self):
        try:
            km = float(self.km.get())
        except ValueError:
            return None
        if km <= 0:
            return None
        base, per_km = self.RATES[self.vehicle.get()]
        return round(base + per_km * km)

    def update_fare(self):
        fare = self.fare()
        self.fare_lbl.config(
            text="Estimated fare: -" if fare is None else f"Estimated fare: Rs {fare}")

    def book(self):
        pickup, drop = self.pickup.get().strip(), self.drop.get().strip()
        fare = self.fare()

        if not pickup or not drop:
            return self.msg.config(text="Enter pickup and drop-off locations.", fg=ERROR)
        if fare is None:
            return self.msg.config(text="Enter a valid distance in km.", fg=ERROR)

        km = float(self.km.get())
        p_pt = self.map.pickup or (None, None)
        d_pt = self.map.drop or (None, None)

        try:
            ride_id = self.db.create_ride(self.user["id"], pickup, drop,
                                          p_pt, d_pt, self.vehicle.get(), fare, km)
        except pymysql.MySQLError as e:
            return self.msg.config(text=f"Database error: {e}", fg=ERROR)

        for entry in (self.pickup, self.drop, self.km):
            entry.delete(0, "end")
        self.map.clear()
        self.update_fare()
        self.msg.config(text=f"Ride R-{ride_id} booked. A driver will be assigned soon.",
                        fg=SUCCESS)

    def cancel(self, tree):
        i = selected_index(tree)
        if i is None:
            return self.msg.config(text="Select a ride first.")
        ride = self.rides[i]
        try:
            ok = self.db.cancel_ride(ride["id"], self.user["id"])
        except pymysql.MySQLError as e:
            return self.msg.config(text=f"Database error: {e}")
        if not ok:
            return self.msg.config(
                text="Only rides that are still Booked can be cancelled.")
        self.show("My Rides")
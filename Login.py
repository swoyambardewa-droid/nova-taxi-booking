"""
Nova Taxi Booking - Login & Registration (Customer / Driver / Admin)
Modules used: tkinter, pymysql, Pillow (+ the Python standard library)

Install:  pip install pymysql pillow
Run:      python Login.py

Files (keep them all in one folder):
    Login.py               login, register and the main window
    database.py            MySQL tables and queries
    map_view.py            the street map
    theme.py               shared colours and widgets
    Customer_Dashboard.py  Driver_Dashboard.py  Admin_Dashboard.py
    assets/background.png  login background (assets/nova.jpg = optional logo)
"""

import os
import tkinter as tk

import pymysql
from PIL import Image, ImageDraw, ImageOps, ImageTk

from database import Database
from Admin_Dashboard import AdminDashboard
from Customer_Dashboard import CustomerDashboard
from Driver_Dashboard import DriverDashboard


# ---------------------------------------------------------------- settings
ADMIN_CODE = "NOVA-ADMIN-2026"  # needed to register an admin account
ROLES = ("customer", "driver", "admin")

NAVY = "#0B1F3A"
GOLD = "#F5B700"
GOLD_HOVER = "#D9A200"
GOLD_TEXT = "#9A6F00"
WHITE = "#FFFFFF"
PAGE_BG = "#F2F5FA"
FIELD_BG = "#F7F9FC"
BORDER = "#D9DEE7"
MUTED = "#6B7280"
ERROR = "#D92D20"
SUCCESS = "#12805C"
FONT = "Segoe UI"

# Images are looked for in the "assets" folder next to this file,
# wherever you start the program from.
ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
HERO_IMAGES = ("background.png", "background_png.png", "background.jpg", "taxi.jpg")
LOGO_IMAGE = os.path.join(ASSETS, "nova.jpg")


def valid_email(email):
    if " " in email or email.count("@") != 1:
        return False
    local, domain = email.split("@")
    return (
        bool(local)
        and "." in domain
        and not domain.startswith(".")
        and not domain.endswith(".")
    )


def valid_phone(phone):
    digits = phone[1:] if phone.startswith("+") else phone
    return digits.isascii() and digits.isdigit() and 7 <= len(digits) <= 15


def strong_password(pwd):
    return (
        len(pwd) >= 8
        and any(ch.isalpha() for ch in pwd)
        and any(ch.isdigit() for ch in pwd)
    )


def load_logo(size):
    """Logo cropped to a smooth circle, or None if the file is missing."""
    try:
        img = Image.open(LOGO_IMAGE).convert("RGBA")
    except OSError:
        return None

    img = ImageOps.fit(img, (size, size), Image.LANCZOS)
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    img.putalpha(mask.resize((size, size), Image.LANCZOS))
    return img


class HeroPanel(tk.Canvas):
    """Full-window background: the taxi photo and the headline."""

    def __init__(self, master):
        super().__init__(master, bg=NAVY, highlightthickness=0, width=1)
        self.source = None
        for name in HERO_IMAGES:
            try:
                self.source = Image.open(os.path.join(ASSETS, name)).convert("RGB")
                break
            except OSError:
                pass
        if self.source is None:
            print("Background image not found. Put background.png in:", ASSETS)
        self.photo = None
        self.job = None
        self.last_size = None
        self.bind("<Configure>", self.on_resize)

    def on_resize(self, _event):
        if self.job:
            self.after_cancel(self.job)
        self.job = self.after(30, self.render)

    def render(self):
        self.job = None
        w, h = self.winfo_width(), self.winfo_height()
        if w < 50 or h < 50:
            return
        if (w, h) == self.last_size:  # already drawn at this size
            return
        self.last_size = (w, h)

        self.delete("all")

        if self.source:
            # keep the taxi on the left, the dark empty side is for the card
            img = ImageOps.fit(self.source, (w, h), Image.LANCZOS,
                               centering=(0.0, 0.5))
            self.photo = ImageTk.PhotoImage(img)
            self.create_image(0, 0, image=self.photo, anchor="nw")

        s = max(0.7, min(1.25, min(w / 900, h / 680)))
        pad, size = int(44 * s), int(34 * s)

        self.create_text(
            pad,
            pad,
            text="Your Journey,",
            fill=WHITE,
            anchor="nw",
            font=(FONT, size, "bold"),
        )
        self.create_text(
            pad,
            pad + int(size * 1.7),
            text="Our Priority.",
            fill=GOLD,
            anchor="nw",
            font=(FONT, size, "bold"),
        )


def form_label(parent, text):
    return tk.Label(
        parent, text=text, bg=WHITE, fg=NAVY, font=(FONT, 10, "bold"), anchor="w"
    )


def form_entry(parent, show=None):
    return tk.Entry(
        parent,
        show=show,
        width=34,
        font=(FONT, 11),
        bg=FIELD_BG,
        fg=NAVY,
        insertbackground=NAVY,
        relief="flat",
        highlightthickness=1,
        highlightbackground=BORDER,
        highlightcolor=GOLD,
    )


def login_button(parent, text, command):
    return tk.Button(
        parent,
        text=text,
        command=command,
        bg=GOLD,
        fg=NAVY,
        activebackground=GOLD_HOVER,
        activeforeground=NAVY,
        font=(FONT, 12, "bold"),
        relief="flat",
        cursor="hand2",
        pady=8,
    )


def link(parent, text, command):
    lbl = tk.Label(
        parent,
        text=text,
        bg=WHITE,
        fg=GOLD_TEXT,
        cursor="hand2",
        font=(FONT, 10, "bold"),
    )
    lbl.bind("<Button-1>", lambda e: command())
    return lbl


def role_bar(parent, var, command):
    bar = tk.Frame(parent, bg=WHITE)
    for r in ROLES:
        tk.Radiobutton(
            bar,
            text=r.title(),
            variable=var,
            value=r,
            command=command,
            indicatoron=0,
            width=10,
            pady=6,
            bg="#EEF1F6",
            fg=NAVY,
            selectcolor=GOLD,
            activebackground=GOLD_HOVER,
            relief="flat",
            font=(FONT, 10, "bold"),
        ).pack(side="left", expand=True, fill="x", padx=1)
    return bar


class Card(tk.Frame):
    """White card centred on the right side. Children are stacked by add()."""

    def __init__(self, master):
        super().__init__(
            master,
            bg=WHITE,
            padx=32,
            pady=26,
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        self.columnconfigure(0, weight=1)
        self.row = 0
        self.logo_img = None
        self.place(relx=0.78, rely=0.5, anchor="center")

    def add(self, widget, pady=0, **kw):
        widget.grid(row=self.row, column=0, sticky="ew", pady=pady, **kw)
        self.row += 1
        return widget

    def heading(self, title, subtitle):
        top = tk.Frame(self, bg=WHITE)
        logo = load_logo(52)
        if logo:
            self.logo_img = ImageTk.PhotoImage(logo)
            tk.Label(top, image=self.logo_img, bg=WHITE).pack(side="left", padx=(0, 12))
        tk.Label(top, text=title, bg=WHITE, fg=NAVY, font=(FONT, 24, "bold")).pack(
            side="left"
        )
        self.add(top)
        self.add(
            tk.Label(
                self, text=subtitle, bg=WHITE, fg=MUTED, font=(FONT, 10), anchor="w"
            ),
            pady=(4, 14),
        )

    def message_label(self):
        self.msg_lbl = self.add(
            tk.Label(
                self,
                text="",
                bg=WHITE,
                fg=ERROR,
                font=(FONT, 10),
                wraplength=320,
                justify="left",
                anchor="w",
            ),
            pady=(8, 4),
        )

    def msg(self, text, color=ERROR):
        self.msg_lbl.config(text=text, fg=color)


class LoginCard(Card):
    def __init__(self, app, prefill=None):
        super().__init__(app.right)
        self.app = app
        self.role = tk.StringVar(value="customer")
        self.show_pw = tk.BooleanVar(value=False)

        self.heading("Welcome back", "Sign in to continue.")
        self.add(role_bar(self, self.role, self.clear))

        self.add(form_label(self, "Email address"), pady=(14, 3))
        self.email_e = self.add(form_entry(self), ipady=6)

        self.add(form_label(self, "Password"), pady=(12, 3))
        self.pw_e = self.add(form_entry(self, show="\u2022"), ipady=6)

        self.add(
            tk.Checkbutton(
                self,
                text="Show password",
                variable=self.show_pw,
                command=self.toggle_pw,
                bg=WHITE,
                fg=MUTED,
                font=(FONT, 10),
                activebackground=WHITE,
                anchor="w",
            ),
            pady=(8, 0),
        )

        self.message_label()
        self.add(login_button(self, "Log In", self.handle_login))

        row = tk.Frame(self, bg=WHITE)
        tk.Label(row, text="New to Nova?", bg=WHITE, fg=MUTED, font=(FONT, 10)).pack(
            side="left"
        )
        link(row, " Register", app.show_register).pack(side="left")
        self.add(row, pady=(16, 0))

        for e in (self.email_e, self.pw_e):
            e.bind("<Return>", lambda ev: self.handle_login())

        if prefill:
            self.role.set(prefill[0])
            self.email_e.insert(0, prefill[1])
            self.msg("Account created! Enter your password to log in.", SUCCESS)
            self.pw_e.focus_set()

    def clear(self):
        self.email_e.delete(0, "end")
        self.pw_e.delete(0, "end")
        self.msg("")

    def toggle_pw(self):
        self.pw_e.config(show="" if self.show_pw.get() else "\u2022")

    def handle_login(self):
        role = self.role.get()
        email = self.email_e.get().strip().lower()
        pwd = self.pw_e.get()

        if not email or not pwd:
            return self.msg("Please enter your email and password.")

        try:
            user = self.app.db.login(role, email, pwd)
        except pymysql.MySQLError as e:
            return self.msg(f"Database error: {e}")

        if user is None:
            self.pw_e.delete(0, "end")
            return self.msg(f"Invalid email or password for a {role} account.")

        if user["status"] in ("Blocked", "Suspended"):
            self.pw_e.delete(0, "end")
            return self.msg("This account has been blocked by the admin.")

        self.app.show_dashboard(user)


class RegisterCard(Card):
    def __init__(self, app):
        super().__init__(app.right)
        self.app = app
        self.role = tk.StringVar(value="customer")
        self.show_pw = tk.BooleanVar(value=False)

        self.heading("Create account", "Join Nova and ride in minutes.")
        self.add(role_bar(self, self.role, self.toggle_code))

        self.name_e = self.field("Full name")
        self.email_e = self.field("Email address")
        self.phone_e = self.field("Phone (optional)")
        self.pw_e = self.field(
            "Password (8+ characters, letters and numbers)", show="\u2022"
        )
        self.confirm_e = self.field("Confirm password", show="\u2022")

        # Only shown when the Admin role is selected
        self.code_lbl = self.add(form_label(self, "Admin registration code"), pady=(8, 3))
        self.code_e = self.add(form_entry(self, show="\u2022"), ipady=5)
        self.code_lbl.grid_remove()
        self.code_e.grid_remove()

        self.add(
            tk.Checkbutton(
                self,
                text="Show passwords",
                variable=self.show_pw,
                command=self.toggle_pw,
                bg=WHITE,
                fg=MUTED,
                font=(FONT, 10),
                activebackground=WHITE,
                anchor="w",
            ),
            pady=(8, 0),
        )

        self.message_label()
        self.add(login_button(self, "Register", self.handle_register))

        row = tk.Frame(self, bg=WHITE)
        tk.Label(
            row, text="Already have an account?", bg=WHITE, fg=MUTED, font=(FONT, 10)
        ).pack(side="left")
        link(row, " Log in", app.show_login).pack(side="left")
        self.add(row, pady=(14, 0))

        self.confirm_e.bind("<Return>", lambda ev: self.handle_register())

    def field(self, text, show=None):
        self.add(form_label(self, text), pady=(8, 3))
        return self.add(form_entry(self, show=show), ipady=5)

    def toggle_code(self):
        if self.role.get() == "admin":
            self.code_lbl.grid()
            self.code_e.grid()
        else:
            self.code_lbl.grid_remove()
            self.code_e.grid_remove()
            self.code_e.delete(0, "end")

    def toggle_pw(self):
        mark = "" if self.show_pw.get() else "\u2022"
        self.pw_e.config(show=mark)
        self.confirm_e.config(show=mark)

    def handle_register(self):
        role = self.role.get()
        name = self.name_e.get().strip()
        email = self.email_e.get().strip().lower()
        phone = self.phone_e.get().strip().replace(" ", "")
        pwd, confirm = self.pw_e.get(), self.confirm_e.get()

        if not name or not email or not pwd:
            return self.msg("Name, email and password are required.")
        if not valid_email(email):
            return self.msg("Please enter a valid email address.")
        if phone and not valid_phone(phone):
            return self.msg("Phone number should contain 7-15 digits.")
        if not strong_password(pwd):
            return self.msg("Password needs 8+ characters with letters and numbers.")
        if pwd != confirm:
            return self.msg("Passwords do not match.")
        if role == "admin" and self.code_e.get() != ADMIN_CODE:
            return self.msg("Wrong admin registration code.")

        try:
            created = self.app.db.register(role, email, name, phone, pwd)
        except pymysql.MySQLError as e:
            return self.msg(f"Database error: {e}")

        if not created:
            return self.msg(f"A {role} account with this email already exists.")

        # Drivers wait for admin approval, so send them back to log in
        if role == "driver":
            return self.app.show_login(prefill=(role, email))

        # Log the new user in straight away
        try:
            user = self.app.db.login(role, email, pwd)
        except pymysql.MySQLError as e:
            return self.msg(f"Database error: {e}")

        if user is None:
            return self.msg("Account created, but auto-login failed. Please log in.")

        self.app.show_dashboard(user)


class App(tk.Tk):
    def __init__(self, db):
        super().__init__()
        self.db = db
        self.title("Nova - Taxi Booking")
        self.minsize(900, 700)

        w, h = 1120, 720
        x = (self.winfo_screenwidth() - w) // 2
        y = max(0, (self.winfo_screenheight() - h) // 2 - 20)
        self.geometry(f"{w}x{h}+{x}+{y}")

        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)

        self.hero = HeroPanel(self)
        self.hero.grid(row=0, column=0, sticky="nsew")

        # the login / register cards sit on top of the background photo
        self.right = self.hero

        self.card = None
        self.dashboard = None
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.show_login()

    def swap(self, make_card):
        if self.card is not None:
            self.card.destroy()
        self.card = make_card()

    def show_login(self, prefill=None):
        self.swap(lambda: LoginCard(self, prefill))

    def show_register(self):
        self.swap(lambda: RegisterCard(self))

    def show_dashboard(self, user):
        pages = {
            "customer": CustomerDashboard,
            "driver": DriverDashboard,
            "admin": AdminDashboard,
        }
        if self.card is not None:
            self.card.destroy()
            self.card = None
        # The dashboards use the whole window, so hide the login layout
        self.hero.grid_remove()
        self.dashboard = pages[user["role"]](self, user, self.log_out)
        self.dashboard.grid(row=0, column=0, sticky="nsew")

    def log_out(self):
        if self.dashboard is not None:
            self.dashboard.destroy()
            self.dashboard = None
        self.hero.grid(row=0, column=0, sticky="nsew")
        self.update_idletasks()          # let Tk work out the size first
        self.hero.last_size = None       # force a fresh draw
        self.hero.render()
        self.show_login()
        self.update_idletasks()

    def on_close(self):
        self.db.close()
        self.destroy()


if __name__ == "__main__":
    try:
        database = Database()
    except pymysql.MySQLError as err:
        print("Could not connect to MySQL:", err)
        raise SystemExit(1)

    App(database).mainloop()
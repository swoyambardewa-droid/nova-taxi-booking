"""Shared look and base layout for the Nova dashboards (tkinter only)."""

import tkinter as tk
from tkinter import ttk

NAVY = "#0B1F3A"
NAVY_LIGHT = "#16315A"
GOLD = "#F5B700"
GOLD_HOVER = "#D9A200"
WHITE = "#FFFFFF"
PAGE_BG = "#F2F5FA"
FIELD_BG = "#F7F9FC"
BORDER = "#D9DEE7"
MUTED = "#6B7280"
ERROR = "#D92D20"
SUCCESS = "#12805C"
FONT = "Segoe UI"


# ---------------------------------------------------------------- widgets
def label(parent, text, size=10, bold=False, color=NAVY, bg=WHITE, **kw):
    return tk.Label(parent, text=text, bg=bg, fg=color,
                    font=(FONT, size, "bold" if bold else "normal"), **kw)


def make_entry(parent, width=34, show=None):
    return tk.Entry(
        parent, width=width, show=show, font=(FONT, 11), bg=FIELD_BG,
        fg=NAVY, insertbackground=NAVY, relief="flat", highlightthickness=1,
        highlightbackground=BORDER, highlightcolor=GOLD,
    )


def form_field(parent, text, show=None):
    """Label + entry stacked; returns the entry."""
    label(parent, text, 10, True, anchor="w").pack(fill="x", pady=(10, 3))
    entry = make_entry(parent, show=show)
    entry.pack(fill="x", ipady=6)
    return entry


def gold_button(parent, text, command):
    return tk.Button(
        parent, text=text, command=command, bg=GOLD, fg=NAVY,
        activebackground=GOLD_HOVER, activeforeground=NAVY,
        font=(FONT, 11, "bold"), relief="flat", cursor="hand2",
        padx=18, pady=7,
    )


def ghost_button(parent, text, command, color=NAVY):
    return tk.Button(
        parent, text=text, command=command, bg=WHITE, fg=color,
        activebackground="#EEF1F6", activeforeground=color,
        font=(FONT, 10, "bold"), relief="flat", cursor="hand2",
        padx=14, pady=6, highlightthickness=1, highlightbackground=BORDER,
    )


def card(parent, title=None):
    box = tk.Frame(parent, bg=WHITE, highlightthickness=1,
                   highlightbackground=BORDER, padx=20, pady=16)
    if title:
        label(box, title, 13, True).pack(anchor="w", pady=(0, 10))
    return box


def stat_row(parent, items):
    """Row of equal-width stat cards. items = [(title, value), ...]"""
    row = tk.Frame(parent, bg=PAGE_BG)
    for i, (title, value) in enumerate(items):
        row.columnconfigure(i, weight=1, uniform="stat")
        box = tk.Frame(row, bg=WHITE, highlightthickness=1,
                       highlightbackground=BORDER)
        box.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 12, 0))
        tk.Frame(box, bg=GOLD, height=4).pack(fill="x")
        inner = tk.Frame(box, bg=WHITE, padx=18, pady=14)
        inner.pack(fill="both", expand=True)
        label(inner, title, 10, color=MUTED).pack(anchor="w")
        label(inner, str(value), 22, True).pack(anchor="w", pady=(4, 0))
    return row


def info_row(parent, key, value):
    row = tk.Frame(parent, bg=WHITE)
    row.pack(fill="x", pady=5)
    label(row, key, 10, color=MUTED, width=18, anchor="w").pack(side="left")
    label(row, value, 11, True).pack(side="left")


def setup_style():
    style = ttk.Style()
    style.theme_use("clam")
    style.configure("Nova.Treeview", background=WHITE, fieldbackground=WHITE,
                    foreground=NAVY, rowheight=30, borderwidth=0,
                    font=(FONT, 10))
    style.configure("Nova.Treeview.Heading", background=NAVY,
                    foreground=WHITE, font=(FONT, 10, "bold"), relief="flat")
    style.map("Nova.Treeview", background=[("selected", "#FFF1BF")],
              foreground=[("selected", NAVY)])
    style.map("Nova.Treeview.Heading", background=[("active", NAVY_LIGHT)])


def table(parent, columns, rows, widths=None, height=8):
    """Scrollable table. Row i gets iid str(i). Use the .tree attribute."""
    wrap = tk.Frame(parent, bg=WHITE)
    tree = ttk.Treeview(wrap, columns=columns, show="headings",
                        height=height, style="Nova.Treeview")
    for i, col in enumerate(columns):
        tree.heading(col, text=col)
        tree.column(col, width=widths[i] if widths else 120, anchor="w")
    for i, row in enumerate(rows):
        tree.insert("", "end", iid=str(i), values=row)
    bar = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=bar.set)
    tree.pack(side="left", fill="both", expand=True)
    bar.pack(side="right", fill="y")
    wrap.tree = tree
    return wrap


def selected_index(tree):
    sel = tree.selection()
    return int(sel[0]) if sel else None


# ---------------------------------------------------------------- layout
class DashboardBase(tk.Frame):
    """Sidebar + header + content area. Subclasses set ROLE_TITLE and PAGES
    (a list of (menu text, method name)); each page method builds into the
    frame it is given."""

    ROLE_TITLE = ""
    PAGES = []

    def __init__(self, master, user, on_logout):
        super().__init__(master, bg=PAGE_BG)
        setup_style()
        self.user = user
        self.current = None
        self.nav = {}
        self.build_sidebar(on_logout)
        self.build_main()
        self.show(self.PAGES[0][0])

    def build_sidebar(self, on_logout):
        side = tk.Frame(self, bg=NAVY, width=230)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        tk.Label(side, text="NOVA", bg=NAVY, fg=GOLD,
                 font=(FONT, 26, "bold")).pack(anchor="w", padx=24, pady=(26, 0))
        tk.Label(side, text=f"{self.ROLE_TITLE} panel", bg=NAVY, fg="#9FB0C8",
                 font=(FONT, 10)).pack(anchor="w", padx=24, pady=(0, 24))

        for name, _ in self.PAGES:
            btn = tk.Button(
                side, text=name, anchor="w", bg=NAVY, fg=WHITE,
                activebackground=NAVY_LIGHT, activeforeground=GOLD,
                relief="flat", cursor="hand2", font=(FONT, 11, "bold"),
                padx=24, pady=11, command=lambda n=name: self.show(n),
            )
            btn.pack(fill="x")
            self.nav[name] = btn

        gold_button(side, "Log Out", on_logout).pack(
            side="bottom", fill="x", padx=20, pady=20)
        tk.Label(side, text=self.user.get("full_name", "User"), bg=NAVY,
                 fg=WHITE, font=(FONT, 10, "bold")).pack(
            side="bottom", anchor="w", padx=24)

    def build_main(self):
        main = tk.Frame(self, bg=PAGE_BG)
        main.pack(side="right", fill="both", expand=True)

        header = tk.Frame(main, bg=WHITE, height=64, highlightthickness=1,
                          highlightbackground=BORDER)
        header.pack(fill="x")
        header.pack_propagate(False)

        self.page_title = label(header, "", 16, True)
        self.page_title.pack(side="left", padx=28)

        self.header_right = tk.Frame(header, bg=WHITE)
        self.header_right.pack(side="right", padx=20)
        label(self.header_right, f"Welcome, {self.user.get('full_name', 'User')}",
              10, color=MUTED).pack(side="right")

        self.content = tk.Frame(main, bg=PAGE_BG)
        self.content.pack(fill="both", expand=True, padx=28, pady=22)

    def show(self, name):
        self.current = name
        for text, btn in self.nav.items():
            active = text == name
            btn.config(bg=NAVY_LIGHT if active else NAVY,
                       fg=GOLD if active else WHITE)

        for widget in self.content.winfo_children():
            widget.destroy()

        self.page_title.config(text=name)
        getattr(self, dict(self.PAGES)[name])(self.content)


def preview(dashboard_class, user, title):
    """Open a dashboard on its own (used by each file's __main__ block)."""
    root = tk.Tk()
    root.title(title)
    root.geometry("1120x720")
    root.minsize(980, 640)
    dashboard_class(root, user, root.destroy).pack(fill="both", expand=True)
    root.mainloop()
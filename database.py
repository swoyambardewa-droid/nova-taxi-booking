"""
Nova Taxi Booking - database layer (MySQL via pymysql).

Keep this file in the same folder as Login.py.
Install:  pip install pymysql

Tables created automatically:
    nova_users  id, role (customer / driver / admin), identifier (email),
                full_name, phone, salt, password_hash, status
    nova_rides  id, customer_id, driver_id, pickup, drop_off, coordinates,
                vehicle, distance_km, fare, status, created_at, updated_at
Ride status: Booked -> Accepted -> Completed   (or Cancelled)
User status: customers Active / Blocked, drivers Pending / Approved /
             Suspended (new drivers wait for the admin to approve them)
"""

import pymysql
from pymysql.cursors import DictCursor
from pymysql.err import IntegrityError

# ---------------------------------------------------------------- settings
DB_HOST = "localhost"
DB_USER = "root"
DB_PASSWORD = "MY@sql123"  
DB_NAME = "taxi_booking"


# ---------------------------------------------------------------- database
class Database:
    """Passwords are salted and hashed inside MySQL with SHA2."""

    def __init__(self):
        self.conn = pymysql.connect(
            host=DB_HOST, user=DB_USER, password=DB_PASSWORD, charset="utf8mb4"
        )
        with self.conn.cursor() as c:
            c.execute(f"CREATE DATABASE IF NOT EXISTS {DB_NAME}")
            c.execute(f"USE {DB_NAME}")
            c.execute("""
                CREATE TABLE IF NOT EXISTS nova_users (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    role VARCHAR(20) NOT NULL,
                    identifier VARCHAR(255) NOT NULL,
                    full_name VARCHAR(255) NOT NULL,
                    phone VARCHAR(30),
                    salt VARCHAR(64) NOT NULL,
                    password_hash VARCHAR(128) NOT NULL,
                    status VARCHAR(20) NOT NULL DEFAULT 'Active',
                    UNIQUE KEY unique_user (role, identifier)
                )
            """)
            c.execute("""
                CREATE TABLE IF NOT EXISTS nova_rides (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    customer_id INT NOT NULL,
                    driver_id INT NULL,
                    pickup VARCHAR(255) NOT NULL,
                    drop_off VARCHAR(255) NOT NULL,
                    pickup_lat DOUBLE,
                    pickup_lng DOUBLE,
                    drop_lat DOUBLE,
                    drop_lng DOUBLE,
                    vehicle VARCHAR(10) NOT NULL,
                    distance_km DOUBLE,
                    fare INT NOT NULL,
                    status VARCHAR(20) NOT NULL DEFAULT 'Booked',
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                        ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_ride_status (status)
                )
            """)
            # tables made by an older version get the new status column
            c.execute("SHOW COLUMNS FROM nova_users LIKE 'status'")
            if c.fetchone() is None:
                c.execute("ALTER TABLE nova_users ADD COLUMN "
                          "status VARCHAR(20) NOT NULL DEFAULT 'Active'")
                c.execute("UPDATE nova_users SET status = 'Approved' "
                          "WHERE role = 'driver'")
        self.conn.commit()

    def register(self, role, email, name, phone, password):
        """Returns True if created, False if the email already exists."""
        try:
            with self.conn.cursor() as c:
                c.execute("SELECT SHA2(CONCAT(UUID(), RAND()), 256)")
                salt = c.fetchone()[0]
                c.execute(
                    "INSERT INTO nova_users "
                    "(role, identifier, full_name, phone, salt, password_hash, status) "
                    "VALUES (%s, %s, %s, %s, %s, SHA2(CONCAT(%s, %s), 256), %s)",
                    (role, email, name, phone, salt, salt, password,
                     "Pending" if role == "driver" else "Active"),
                )
            self.conn.commit()
            return True
        except IntegrityError:
            self.conn.rollback()
            return False

    def login(self, role, email, password):
        """Returns the user dict if the details are correct, else None."""
        with self.conn.cursor(DictCursor) as c:
            c.execute(
                "SELECT * FROM nova_users WHERE role = %s AND identifier = %s "
                "AND password_hash = SHA2(CONCAT(salt, %s), 256)",
                (role, email, password),
            )
            row = c.fetchone()
        self.conn.commit()
        return row

    # ------------------------------------------------------------ users
    def users(self, role):
        """Registered customers or drivers, oldest first."""
        return self.rows(
            "SELECT id, full_name, identifier, phone, status FROM nova_users "
            "WHERE role = %s ORDER BY id", (role,))

    def user_status(self, user_id):
        found = self.rows("SELECT status FROM nova_users WHERE id = %s", (user_id,))
        return found[0]["status"] if found else None

    def set_user_status(self, user_id, status):
        return self.change(
            "UPDATE nova_users SET status = %s WHERE id = %s "
            "AND role IN ('customer', 'driver')", (status, user_id))

    def delete_user(self, user_id):
        """Removes a customer and cancels their rides that are still Booked."""
        with self.conn.cursor() as c:
            c.execute("UPDATE nova_rides SET status = 'Cancelled' "
                      "WHERE customer_id = %s AND status = 'Booked'", (user_id,))
            c.execute("DELETE FROM nova_users WHERE id = %s "
                      "AND role = 'customer'", (user_id,))
        self.conn.commit()

    # ------------------------------------------------------------ rides
    def rows(self, sql, args=()):
        """Run a SELECT and return a list of dicts."""
        with self.conn.cursor(DictCursor) as c:
            c.execute(sql, args)
            result = c.fetchall()
        self.conn.commit()
        return result

    def change(self, sql, args):
        """Run an UPDATE. Returns True if a row was changed."""
        with self.conn.cursor() as c:
            c.execute(sql, args)
            changed = c.rowcount > 0
        self.conn.commit()
        return changed

    def create_ride(self, customer_id, pickup, drop_off, p_pt, d_pt,
                    vehicle, fare, km):
        """Saves a new ride with status Booked. Returns its id."""
        with self.conn.cursor() as c:
            c.execute(
                "INSERT INTO nova_rides (customer_id, pickup, drop_off, "
                "pickup_lat, pickup_lng, drop_lat, drop_lng, vehicle, "
                "distance_km, fare) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (customer_id, pickup, drop_off, p_pt[0], p_pt[1],
                 d_pt[0], d_pt[1], vehicle, km, fare),
            )
            ride_id = c.lastrowid
        self.conn.commit()
        return ride_id

    def customer_rides(self, customer_id):
        return self.rows(
            "SELECT * FROM nova_rides WHERE customer_id = %s ORDER BY id DESC",
            (customer_id,))

    def open_requests(self):
        """Booked rides that no driver has accepted yet."""
        return self.rows(
            "SELECT r.*, u.full_name AS customer_name FROM nova_rides r "
            "JOIN nova_users u ON u.id = r.customer_id "
            "WHERE r.status = 'Booked' ORDER BY r.id")

    def active_ride(self, driver_id):
        """The ride this driver accepted and has not completed, or None."""
        found = self.rows(
            "SELECT r.*, COALESCE(u.full_name, '(removed user)') AS customer_name "
            "FROM nova_rides r LEFT JOIN nova_users u ON u.id = r.customer_id "
            "WHERE r.driver_id = %s AND r.status = 'Accepted' "
            "ORDER BY r.id LIMIT 1", (driver_id,))
        return found[0] if found else None

    def driver_completed(self, driver_id):
        return self.rows(
            "SELECT * FROM nova_rides WHERE driver_id = %s "
            "AND status = 'Completed' ORDER BY updated_at DESC", (driver_id,))

    def driver_week(self, driver_id):
        """{date: earnings} for the last 7 days."""
        found = self.rows(
            "SELECT DATE(updated_at) AS day, SUM(fare) AS total "
            "FROM nova_rides WHERE driver_id = %s AND status = 'Completed' "
            "AND updated_at >= CURDATE() - INTERVAL 6 DAY "
            "GROUP BY DATE(updated_at)", (driver_id,))
        return {r["day"]: int(r["total"]) for r in found}

    def all_rides(self):
        return self.rows(
            "SELECT r.*, COALESCE(cu.full_name, '(removed user)') AS customer_name, "
            "du.full_name AS driver_name FROM nova_rides r "
            "LEFT JOIN nova_users cu ON cu.id = r.customer_id "
            "LEFT JOIN nova_users du ON du.id = r.driver_id "
            "ORDER BY r.id DESC")

    def accept_ride(self, ride_id, driver_id):
        """False if another driver (or a cancel) got there first."""
        return self.change(
            "UPDATE nova_rides SET status = 'Accepted', driver_id = %s "
            "WHERE id = %s AND status = 'Booked'", (driver_id, ride_id))

    def complete_ride(self, ride_id, driver_id):
        return self.change(
            "UPDATE nova_rides SET status = 'Completed' "
            "WHERE id = %s AND driver_id = %s AND status = 'Accepted'",
            (ride_id, driver_id))

    def cancel_ride(self, ride_id, customer_id):
        """Only a still-Booked ride can be cancelled."""
        return self.change(
            "UPDATE nova_rides SET status = 'Cancelled' "
            "WHERE id = %s AND customer_id = %s AND status = 'Booked'",
            (ride_id, customer_id))

    def close(self):
        if self.conn.open:
            self.conn.close()
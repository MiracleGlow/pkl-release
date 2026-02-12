"""
Calendar Reminder Scheduler
Sends push + in-app notifications for upcoming calendar events.
Uses calendar_reminders_sent table for deduplication.
Runs every 60 seconds via threading.Timer.
"""

import threading
import os
import json
import logging
from datetime import datetime, timedelta, time as dt_time
import mysql.connector

try:
    from pywebpush import webpush, WebPushException
except ImportError:
    webpush = None
    WebPushException = Exception

logger = logging.getLogger(__name__)

# Global flag to prevent multiple scheduler instances
_scheduler_started = False
_scheduler_lock = threading.Lock()


def get_standalone_db():
    """Create a standalone DB connection (not tied to Flask request context)."""
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "localhost"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASS", ""),
        database=os.getenv("DB_NAME", "ozify"),
        port=int(os.getenv("DB_PORT", 3306))
    )


def send_push_to_user(db, cursor, user_id, title, body, url="/kalender"):
    """Send push notification to a specific user."""
    if not webpush:
        return

    vapid_private = os.getenv("VAPID_PRIVATE_KEY")
    vapid_email = os.getenv("VAPID_CLAIM_EMAIL")
    if not vapid_private or not vapid_email:
        return

    cursor.execute("SELECT * FROM push_subscriptions WHERE user_id=%s", (user_id,))
    subscriptions = cursor.fetchall()

    if not subscriptions:
        return

    payload = json.dumps({
        "title": title,
        "body": body,
        "url": url,
        "icon": "/static/icons/icon-192.png"
    })

    for sub in subscriptions:
        try:
            webpush(
                subscription_info={
                    "endpoint": sub['endpoint'],
                    "keys": {
                        "p256dh": sub['p256dh'],
                        "auth": sub['auth']
                    }
                },
                data=payload,
                vapid_private_key=vapid_private,
                vapid_claims={"sub": vapid_email}
            )
        except WebPushException as ex:
            if hasattr(ex, 'response') and ex.response and ex.response.status_code == 410:
                cursor.execute("DELETE FROM push_subscriptions WHERE id=%s", (sub['id'],))
                db.commit()
        except Exception as e:
            logger.warning(f"Push error for user {user_id}: {e}")


def create_inapp_notification(db, cursor, sender_id, user_id, title, content):
    """Create an in-app notification for a user."""
    try:
        cursor.execute("""
            INSERT INTO notifications
                (sender_id, title, category, content, target_type, target_id, created_at)
            VALUES (%s, %s, 'pengingat', %s, 'user', %s, NOW())
        """, (sender_id, title, content, user_id))
        db.commit()
    except Exception as e:
        logger.error(f"In-app notification error: {e}")


def _parse_start_time(st):
    """Normalize MySQL TIME/DATETIME column value to a Python time object."""
    if isinstance(st, timedelta):
        total_secs = int(st.total_seconds())
        h, rem = divmod(total_secs, 3600)
        m, s = divmod(rem, 60)
        return dt_time(h, m, s)
    elif isinstance(st, datetime):
        return st.time()
    elif isinstance(st, dt_time):
        return st
    return None


def _format_time_str(st):
    """Format start_time for display in notification body."""
    if isinstance(st, timedelta):
        total_secs = int(st.total_seconds())
        h, rem = divmod(total_secs, 3600)
        m, _ = divmod(rem, 60)
        return f"{h:02d}:{m:02d}"
    elif hasattr(st, 'strftime'):
        return st.strftime('%H:%M')
    return ""


def cleanup_stale_reminders(cursor, db):
    """Remove calendar_reminders_sent records for events that already passed (> 7 days ago)."""
    try:
        cutoff = (datetime.now() - timedelta(days=7)).date()
        cursor.execute("""
            DELETE crs FROM calendar_reminders_sent crs
            JOIN calendar_events ce ON crs.event_id = ce.id
            WHERE ce.event_date < %s
        """, (cutoff,))
        deleted = cursor.rowcount
        if deleted > 0:
            db.commit()
            logger.info(f"Cleaned up {deleted} stale reminder records")
    except Exception as e:
        logger.warning(f"Stale reminder cleanup error: {e}")


def check_and_send_reminders():
    """
    Main reminder check.
    For each event with reminder_minutes set (non-NULL):
      - Compute reminder_time = event_datetime - reminder_minutes
      - If reminder_time <= now AND not already sent → send to all participants
    """
    db = None
    try:
        db = get_standalone_db()
        cursor = db.cursor(dictionary=True)

        now = datetime.now()

        # Find events with reminder_minutes set, happening in the future (or today),
        # that have start_time (event stamps without time don't get reminders).
        # We look ahead up to 3 days max to keep the query bounded.
        max_lookahead = now.date() + timedelta(days=3)

        cursor.execute("""
            SELECT e.id, e.title, e.event_date, e.start_time, e.type,
                   e.reminder_minutes, e.recurrence_parent_id, e.created_by
            FROM calendar_events e
            WHERE e.reminder_minutes IS NOT NULL
              AND e.start_time IS NOT NULL
              AND e.event_date >= %s
              AND e.event_date <= %s
              AND e.type IN ('kegiatan', 'divisi')
        """, (now.date(), max_lookahead))

        events = cursor.fetchall()

        for event in events:
            # Build full event datetime from event_date + start_time
            st = _parse_start_time(event['start_time'])
            if st is None:
                continue
            event_dt = datetime.combine(event['event_date'], st)

            # Calculate when the reminder should fire
            reminder_time = event_dt - timedelta(minutes=event['reminder_minutes'])

            # Check: reminder_time should have passed, but event hasn't started yet
            if reminder_time > now:
                continue  # Too early to send
            if event_dt < now:
                continue  # Event already passed, skip

            # Get participants from the parent event
            parent_id = event['recurrence_parent_id'] or event['id']

            cursor.execute("""
                SELECT user_id FROM calendar_event_participants
                WHERE event_id = %s
            """, (parent_id,))
            participants = cursor.fetchall()

            if not participants:
                continue

            # Build notification content
            time_str = _format_time_str(event['start_time'])

            mins = event['reminder_minutes']
            if mins < 60:
                time_label = f"{mins} menit lagi"
            elif mins < 1440:
                hours = mins // 60
                time_label = f"{hours} jam lagi"
            else:
                days = mins // 1440
                time_label = f"{days} hari lagi"

            notif_title = f"🔔 Pengingat: {event['title']}"
            body = f"Kegiatan '{event['title']}' akan dimulai {time_label} (pukul {time_str})."

            for p in participants:
                uid = p['user_id']

                # Check if already sent (deduplication)
                cursor.execute("""
                    SELECT id FROM calendar_reminders_sent
                    WHERE event_id = %s AND user_id = %s
                """, (event['id'], uid))

                if cursor.fetchone():
                    continue  # Already sent, skip

                # Send push notification
                send_push_to_user(db, cursor, uid, notif_title, body)

                # Create in-app notification
                create_inapp_notification(db, cursor, event['created_by'], uid, notif_title, body)

                # Mark as sent
                try:
                    cursor.execute("""
                        INSERT INTO calendar_reminders_sent (event_id, user_id)
                        VALUES (%s, %s)
                    """, (event['id'], uid))
                    db.commit()
                except Exception:
                    pass  # UNIQUE constraint: already sent

        # Periodically clean up old reminder records (events > 7 days ago)
        cleanup_stale_reminders(cursor, db)

        cursor.close()
        logger.debug(f"Reminder check completed at {now.isoformat()}")

    except Exception as e:
        logger.error(f"Reminder check error: {e}")
    finally:
        if db:
            try:
                db.close()
            except Exception:
                pass


def start_reminder_scheduler(app=None, interval_seconds=60):
    """
    Start a recurring timer that checks for reminders every `interval_seconds`.
    Uses a global lock to guarantee only one scheduler instance runs,
    even with multiple WSGI workers.
    """
    global _scheduler_started

    with _scheduler_lock:
        if _scheduler_started:
            return
        _scheduler_started = True

    def run():
        check_and_send_reminders()
        # Schedule next run — always re-schedule even if check_and_send_reminders raised
        timer = threading.Timer(interval_seconds, run)
        timer.daemon = True
        timer.start()

    # Initial delay of 15 seconds to let the app start up
    timer = threading.Timer(15, run)
    timer.daemon = True
    timer.start()
    logger.info(f"Calendar reminder scheduler started (interval: {interval_seconds}s)")

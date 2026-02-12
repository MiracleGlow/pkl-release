import os
from app import create_app
from app.scheduler import start_reminder_scheduler

app = create_app()

if __name__ == '__main__':
    # Start reminder scheduler only in the main process (not reloader child)
    if not os.environ.get('WERKZEUG_RUN_MAIN'):
        start_reminder_scheduler(app)

    app.run(debug=True, host='0.0.0.0', port=6700)

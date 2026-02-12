from functools import wraps
from flask import session, redirect, url_for, render_template

def login_required(route_func):
    @wraps(route_func)
    def wrapper(*args, **kwargs):
        if "username" not in session:
            return redirect(url_for("auth.login"))
        return route_func(*args, **kwargs)
    return wrapper

def superadmin_required(route_func):
    @wraps(route_func)
    def wrapper(*args, **kwargs):
        if "username" not in session or session.get("role") != "superadmin":
            return render_template("403.html", message="Hanya Superadmin yang dapat mengakses halaman ini."), 403
        return route_func(*args, **kwargs)
    return wrapper

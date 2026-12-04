import os
from flask import Flask, render_template, request, session, redirect, url_for
from github import Github

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret")

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")
GITHUB_REPO = os.environ.get("GITHUB_REPO")
CONTENT_PATH = "content/index.html"
BRANCH = "main"
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")

gh = Github(GITHUB_TOKEN)
repo = gh.get_repo(GITHUB_REPO)

@app.route("/")
def index():
    content = repo.get_contents(CONTENT_PATH, ref=BRANCH)
    html = content.decoded_content.decode("utf-8")
    return html, 200, {"Content-Type": "text/html; charset=utf-8"}

@app.route("/admin", methods=["GET", "POST"])
def admin():
    if not session.get("logged_in"):
        if request.method == "POST" and request.form.get("password") == ADMIN_PASSWORD:
            session["logged_in"] = True
            return redirect(url_for("admin"))
        return render_template("login.html")

    if request.method == "POST":
        new_html = request.form.get("html")
        commit_msg = request.form.get("commit_msg", "Обновление через админку")
        try:
            file = repo.get_contents(CONTENT_PATH, ref=BRANCH)
            repo.update_file(CONTENT_PATH, commit_msg, new_html, file.sha, branch=BRANCH)
            return "<h2>Успешно сохранено! Сайт обновится через 1-2 минуты.</h2><a href='/admin'>Вернуться в редактор</a> | <a href='/'>На сайт</a>"
        except Exception as e:
            return f"Ошибка при сохранении: {e}", 500

    content = repo.get_contents(CONTENT_PATH, ref=BRANCH)
    html = content.decoded_content.decode("utf-8")
    return render_template("admin.html", html=html)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

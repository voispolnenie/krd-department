import os
import uuid
from datetime import datetime
from flask import Flask, render_template, request, jsonify, redirect, url_for, session
from github import Github, GithubException
from functools import wraps

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")

# --- Конфигурация GitHub (задаётся в переменных окружения Timeweb) ---
GITHUB_TOKEN = os.environ["GITHUB_TOKEN"]          # токен с правами repo
GITHUB_REPO  = os.environ["GITHUB_REPO"]           # например "myuser/krd-department"
GITHUB_BASE_BRANCH = os.environ.get("GITHUB_BASE_BRANCH", "main")
ADMIN_GITHUB_LOGIN = os.environ["ADMIN_GITHUB_LOGIN"]  # ваш GitHub-логин

gh = Github(GITHUB_TOKEN)
repo = gh.get_repo(GITHUB_REPO)

# Путь к редактируемому файлу внутри репозитория
CONTENT_PATH = "content/index.html"


def admin_required(f):
    """Простая защита: админ определяется по GitHub-логину в сессии."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if session.get("github_login") != ADMIN_GITHUB_LOGIN:
            return "Доступ только для администратора", 403
        return f(*args, **kwargs)
    return decorated


# ------------------------------------------------------------------
# Публичный просмотр страницы
# ------------------------------------------------------------------
@app.route("/")
def index():
    content = repo.get_contents(CONTENT_PATH, ref=GITHUB_BASE_BRANCH)
    html = content.decoded_content.decode("utf-8")
    return html  # отдаём готовый HTML как есть


# ------------------------------------------------------------------
# Редактор GrapesJS (доступен всем авторизованным)
# ------------------------------------------------------------------
@app.route("/edit")
def edit():
    content = repo.get_contents(CONTENT_PATH, ref=GITHUB_BASE_BRANCH)
    current_html = content.decoded_content.decode("utf-8")
    return render_template(
        "editor.html",
        current_html=current_html,
        is_admin=(session.get("github_login") == ADMIN_GITHUB_LOGIN),
    )


# ------------------------------------------------------------------
# Сохранение правки → создание PR
# ------------------------------------------------------------------
@app.route("/save", methods=["POST"])
def save():
    data = request.get_json()
    new_html = data.get("html", "")
    comment = data.get("comment", "Правка без комментария")

    if not new_html.strip():
        return jsonify(error="Пустой HTML"), 400

    user_login = session.get("github_login", "anonymous")
    branch_name = f"edit/{user_login}-{uuid.uuid4().hex[:6]}"

    try:
        # 1. Получаем текущий SHA файла в main
        main_ref = repo.get_git_ref(f"heads/{GITHUB_BASE_BRANCH}")
        base_sha = main_ref.object.sha

        # 2. Создаём новую ветку от main
        repo.create_git_ref(ref=f"refs/heads/{branch_name}", sha=base_sha)

        # 3. Коммитим изменённый файл в новую ветку
        old_file = repo.get_contents(CONTENT_PATH, ref=branch_name)
        repo.update_file(
            path=CONTENT_PATH,
            message=f"Правка от {user_login}: {comment}",
            content=new_html,
            sha=old_file.sha,
            branch=branch_name,
        )

        # 4. Открываем Pull Request
        pr = repo.create_pull(
            title=f"[Правка] {comment[:80]}",
            body=(
                f"**Автор:** @{user_login}\n\n"
                f"**Комментарий:** {comment}\n\n"
                f"---\n"
                f"_PR создан автоматически через редактор департамента._"
            ),
            head=branch_name,
            base=GITHUB_BASE_BRANCH,
        )

        return jsonify(ok=True, pr_url=pr.html_url, pr_number=pr.number)

    except GithubException as e:
        return jsonify(error=f"Ошибка GitHub: {e.data.get('message', str(e))}"), 500


# ------------------------------------------------------------------
# Вебхук для GitHub OAuth (упрощённо — можно заменить на готовый Flask-Dance)
# ------------------------------------------------------------------
@app.route("/auth/github")
def auth_github():
    # Здесь — редирект на GitHub OAuth. Для простоты предполагаем,
    # что вы уже настроили OAuth App и получаете login через callback.
    # В реальном коде используйте flask-dance или authlib.
    session["github_login"] = request.args.get("login", "guest")
    return redirect(url_for("edit"))


# ------------------------------------------------------------------
# Админ-панель (список PR)
# ------------------------------------------------------------------
@app.route("/admin")
@admin_required
def admin_panel():
    pulls = repo.get_pulls(state="open", base=GITHUB_BASE_BRANCH)
    return "<br>".join([f'<a href="{p.html_url}">{p.title}</a>' for p in pulls]) or "Нет открытых PR"

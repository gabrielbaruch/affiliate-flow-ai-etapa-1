"""Comandos administrativos: python -m app.cli --help"""

import argparse
import getpass
import sys

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import models  # noqa: F401  (registra todos os modelos)
from app.core.database import get_sessionmaker
from app.modules.auth import service, two_factor
from app.modules.auth.models import AdminUser
from app.modules.auth.passwords import WeakPasswordError


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    password = getpass.getpass("Senha (não aparece na tela): ")
    if getpass.getpass("Repita a senha: ") != password:
        raise SystemExit("As senhas não conferem.")
    return password


def _disable_two_factor(db: Session) -> None:
    print("Use só se perdeu o celular e os códigos de recuperação. O login pedirá só a senha.")
    if input("Digite DESLIGAR para continuar: ").strip() != "DESLIGAR":
        raise SystemExit("Nada foi alterado.")
    if not two_factor.disable_from_terminal(db):
        raise SystemExit("A verificação em duas etapas não está ativa.")
    print("Desligada. Todas as sessões foram encerradas.")


def _check_two_factor(db: Session) -> None:
    """Sai com erro se o login ainda pede só a senha. Usado antes de abrir o painel à internet."""
    admin = db.scalar(select(AdminUser))
    if admin is None or admin.totp_enabled_at is None:
        raise SystemExit("A verificação em duas etapas não está ativa.")
    print("A verificação em duas etapas está ativa.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-admin", help="cria o administrador único")
    create.add_argument("--email", help="se omitido, será perguntado")
    reset = commands.add_parser("reset-password", help="troca a senha e encerra as sessões")
    for command in (create, reset):
        command.add_argument("--password-stdin", action="store_true", help="lê a senha do stdin")
    commands.add_parser("check-2fa", help="confere a verificação em duas etapas")
    commands.add_parser("disable-2fa", help="desliga a verificação em duas etapas")
    args = parser.parse_args(argv)

    try:
        with get_sessionmaker()() as db:
            if args.command == "create-admin":
                raw_email = args.email or input("E-mail do administrador: ")
                email = TypeAdapter(EmailStr).validate_python(raw_email.strip())
                admin = service.create_admin(db, email, _read_password(args.password_stdin))
                print(f"Administrador criado: {admin.email}")
            elif args.command == "check-2fa":
                _check_two_factor(db)
            elif args.command == "disable-2fa":
                _disable_two_factor(db)
            else:
                service.reset_password(db, _read_password(args.password_stdin))
                print("Senha alterada. Todas as sessões foram encerradas.")
    except ValidationError as exc:
        raise SystemExit("E-mail inválido.") from exc
    except WeakPasswordError as exc:
        raise SystemExit(str(exc)) from exc
    except service.AdminAlreadyExistsError as exc:
        raise SystemExit("Já existe um administrador. Use reset-password.") from exc
    except service.AdminNotFoundError as exc:
        raise SystemExit("Nenhum administrador cadastrado. Use create-admin.") from exc


if __name__ == "__main__":
    main()

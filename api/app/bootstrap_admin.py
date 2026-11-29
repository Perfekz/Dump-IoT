from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models.usuario import Usuario
from app.security import hash_password


def main() -> None:
    nombre = input("Nombre del administrador: ").strip()
    try:
        correo = str(TypeAdapter(EmailStr).validate_python(input("Correo: ").strip())).lower()
    except ValidationError as exc:
        raise SystemExit("El correo ingresado no es válido.") from exc

    password = getpass("Contraseña (mínimo 8 caracteres): ")
    if len(password) < 8:
        raise SystemExit("La contraseña debe tener al menos 8 caracteres.")
    if password != getpass("Confirmar contraseña: "):
        raise SystemExit("Las contraseñas no coinciden.")
    if not nombre or len(nombre) > 120:
        raise SystemExit("El nombre debe tener entre 1 y 120 caracteres.")

    with SessionLocal() as db:
        existing = db.scalar(select(Usuario).where(Usuario.correo == correo))
        if existing is not None:
            raise SystemExit("Ya existe una cuenta con ese correo; no se modificó.")
        admin = Usuario(
            nombre=nombre,
            correo=correo,
            contrasena_hash=hash_password(password),
            rol="admin",
            puntos_acumulados=0,
            puntos_canjeados=0,
        )
        db.add(admin)
        db.commit()
    print("Administrador creado.")


if __name__ == "__main__":
    main()

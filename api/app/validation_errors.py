from typing import Any


_ERROR_MESSAGES = {
    "bool_parsing": "El valor debe ser verdadero o falso.",
    "decimal_max_digits": "El número tiene más dígitos de los permitidos.",
    "decimal_max_places": "El número tiene más decimales de los permitidos.",
    "decimal_parsing": "El valor debe ser un número válido.",
    "decimal_type": "El valor debe ser un número válido.",
    "datetime_from_date_parsing": "El valor debe ser una fecha y hora válida.",
    "datetime_parsing": "El valor debe ser una fecha y hora válida.",
    "extra_forbidden": "Este campo no está permitido.",
    "float_parsing": "El valor debe ser un número válido.",
    "greater_than": "El valor no supera el mínimo permitido.",
    "greater_than_equal": "El valor es menor que el mínimo permitido.",
    "int_parsing": "El valor debe ser un número entero.",
    "json_invalid": "El contenido debe ser JSON válido.",
    "missing": "Este campo es obligatorio.",
    "string_parsing": "El valor debe ser texto.",
    "string_too_long": "El texto supera la longitud máxima permitida.",
    "string_too_short": "El texto no alcanza la longitud mínima requerida.",
    "string_type": "El valor debe ser texto.",
    "uuid_parsing": "El valor debe ser un UUID válido.",
    "uuid_type": "El valor debe ser un UUID válido.",
}


def translate_validation_errors(
    errors: list[dict[str, Any]],
) -> list[dict[str, str]]:
    translated = []
    for error in errors:
        location = ".".join(
            str(part) for part in error.get("loc", ()) if part != "body"
        )
        error_type = str(error.get("type", ""))
        context = error.get("ctx", {})
        context_error = context.get("error") if isinstance(context, dict) else None

        if error_type == "value_error" and isinstance(context_error, ValueError):
            message = str(context_error)
        else:
            message = _ERROR_MESSAGES.get(
                error_type,
                "El valor no cumple el formato requerido.",
            )

        translated.append({"field": location, "message": message})

    return translated

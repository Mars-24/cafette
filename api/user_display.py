"""Affichage d'un nom utilisateur lisible (API uniquement)."""


def get_user_display_name(user) -> str:
    """
    Nom pour logs / annulations / réponses API.

    [CustomUser] n'hérite pas de AbstractUser : pas de get_full_name(),
    USERNAME_FIELD = email, username souvent vide.
    """
    if user is None:
        return 'Utilisateur'

    full_name_method = getattr(user, 'full_name', None)
    if callable(full_name_method):
        name = str(full_name_method()).strip()
        if name:
            return name

    get_full_name = getattr(user, 'get_full_name', None)
    if callable(get_full_name):
        name = str(get_full_name() or '').strip()
        if name:
            return name

    first_name = (getattr(user, 'first_name', '') or '').strip()
    last_name = (getattr(user, 'last_name', '') or '').strip()
    combined = f'{first_name} {last_name}'.strip()
    if combined:
        return combined

    username = getattr(user, 'username', None)
    if username:
        name = str(username).strip()
        if name:
            return name

    get_username = getattr(user, 'get_username', None)
    if callable(get_username):
        name = str(get_username() or '').strip()
        if name:
            return name

    email = getattr(user, 'email', None)
    if email:
        name = str(email).strip()
        if name:
            return name

    return 'Utilisateur'

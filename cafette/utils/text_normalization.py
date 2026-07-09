"""
Utilitaires pour la normalisation de texte dans les recherches.
Permet de rechercher sans tenir compte des accents et de la casse.
Ex: 'Dègue' -> 'degue', 'ÉMILE' -> 'emile'
"""
import unicodedata


def normalize_search_text(text: str) -> str:
    """
    Normalise un texte pour la recherche en retirant les accents et en mettant en minuscules.

    Args:
        text: Le texte à normaliser

    Returns:
        Le texte normalisé (sans accents, en minuscules)

    Examples:
        >>> normalize_search_text('Dègue')
        'degue'
        >>> normalize_search_text('ÉMILE')
        'emile'
        >>> normalize_search_text('Côte d\'Ivoire')
        "cote d'ivoire"
    """
    if not text:
        return ''

    # Décompose les caractères Unicode (sépare les lettres de leurs accents)
    # NFD = Normalization Form Canonical Decomposition
    nfd = unicodedata.normalize('NFD', text)

    # Filtre les caractères de combinaison (accents)
    # Mn = Nonspacing_Mark (catégorie Unicode pour les accents)
    without_accents = ''.join(
        char for char in nfd
        if unicodedata.category(char) != 'Mn'
    )

    # Convertit en minuscules
    return without_accents.lower()

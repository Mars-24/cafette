"""
API views pour la fonctionnalité de contact
"""
import logging
from rest_framework import status as http_status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.core.mail import send_mail
from django.conf import settings

logger = logging.getLogger('cafette.contact')


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def send_contact_email(request):
    """
    Envoie un email de contact à escaleafricain@gmail.com

    Données attendues:
    {
        "first_name": "John",
        "last_name": "Doe",
        "email": "john.doe@example.com",
        "message": "Votre message ici"
    }
    """
    try:
        # Récupérer les données du formulaire
        first_name = request.data.get('first_name', '').strip()
        last_name = request.data.get('last_name', '').strip()
        email = request.data.get('email', '').strip()
        message = request.data.get('message', '').strip()

        # Validation
        if not all([first_name, last_name, email, message]):
            return Response(
                {'detail': 'Tous les champs sont obligatoires.'},
                status=http_status.HTTP_400_BAD_REQUEST
            )

        # Informations de l'utilisateur connecté
        user = request.user
        user_full_name = f"{getattr(user, 'first_name', '')} {getattr(user, 'last_name', '')}".strip()
        user_email = getattr(user, 'email', 'N/A')
        user_username = getattr(user, 'username', 'N/A')

        # Construire le message email
        email_subject = f"[Cafette Contact] Message de {first_name} {last_name}"
        email_body = f"""
Nouveau message de contact reçu depuis l'application Cafette Mobile

=== INFORMATIONS DE L'EXPÉDITEUR ===
Nom : {first_name} {last_name}
Email : {email}

=== COMPTE UTILISATEUR ===
Nom complet : {user_full_name}
Email utilisateur : {user_email}
Username : {user_username}

=== MESSAGE ===
{message}

---
Cet email a été envoyé automatiquement depuis l'application Cafette Mobile.
"""

        # Envoyer l'email
        recipient_email = 'escaleafricain@gmail.com'

        try:
            send_mail(
                subject=email_subject,
                message=email_body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[recipient_email],
                fail_silently=False,
            )

            logger.info(
                f'[Contact] Email envoyé avec succès de {email} ({user_username}) à {recipient_email}'
            )

            return Response(
                {
                    'detail': 'Votre message a été envoyé avec succès. Nous vous répondrons dans les plus brefs délais.',
                    'success': True
                },
                status=http_status.HTTP_200_OK
            )

        except Exception as mail_error:
            logger.error(f'[Contact] Erreur lors de l\'envoi de l\'email: {mail_error}')
            return Response(
                {'detail': 'Une erreur est survenue lors de l\'envoi du message. Veuillez réessayer plus tard.'},
                status=http_status.HTTP_500_INTERNAL_SERVER_ERROR
            )

    except Exception as e:
        logger.error(f'[Contact] Erreur inattendue: {e}')
        return Response(
            {'detail': 'Une erreur inattendue est survenue.'},
            status=http_status.HTTP_500_INTERNAL_SERVER_ERROR
        )

import secrets
import string
import os

from django.db import transaction
from django.conf import settings

from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet

from accounts.models import CustomUser
from organizations.models import ParentAccountCredential, ParentProfile


# -----------------------------
# Password Generator
# -----------------------------
def generate_password(length=10):
    chars = string.ascii_letters + string.digits
    return ''.join(secrets.choice(chars) for _ in range(length))


# -----------------------------
# Parent Identifier Generator
# -----------------------------
def generate_parent_identifier(org):
    last_parent = (
        ParentProfile.objects
        .select_for_update()
        .filter(organization=org)
        .order_by("-created_at")
        .select_related("user")
        .first()
    )

    if last_parent and last_parent.user:
        try:
            last_identifier = last_parent.user.identifier
            serial = int(last_identifier.split("PA")[-1]) + 1
        except (ValueError, AttributeError):
            serial = 1
    else:
        serial = 1

    identifier = f"{org.card_prefix}PA{serial:05d}"
    return identifier, serial


def get_next_parent_serial(org):
    """
    Return the next serial number for a parent identifier
    based on the last ParentAccountCredential created.
    """
    last_credential = (
        ParentAccountCredential.objects
        .filter(organization=org)
        .order_by("-created_at")
        .first()
    )

    if last_credential and last_credential.identifier:
        try:
            # extract the number part after "PA"
            serial = int(last_credential.identifier.split("PA")[-1]) + 1
        except (ValueError, AttributeError):
            serial = 1
    else:
        serial = 1

    return serial


# -----------------------------
# Invitation PDF
# -----------------------------
import os
from django.conf import settings
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Image,
    Table, TableStyle, HRFlowable, ListFlowable, ListItem
)
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import KeepInFrame
from reportlab.platypus import Table, TableStyle, Paragraph, Spacer


def generate_parent_invitation_pdf(identifier, password, parent):
    import logging
    logger = logging.getLogger(__name__)

    # ✅ FIX: Ensure organization context is set for TenantManager
    from cafette.context import set_current_organization
    if parent.organization:
        set_current_organization(parent.organization)
        logger.info(f"Set organization context to: {parent.organization.name}")
    else:
        logger.warning(f"Parent {parent.full_name} has no organization!")

    try:
        folder = os.path.join(settings.MEDIA_ROOT, "parent_invitations")
        os.makedirs(folder, exist_ok=True)

        filename = os.path.join(
            folder,
            f"{identifier}_{parent.last_name}_{parent.first_name}.pdf"
        )
        logger.info(f"Generating PDF: {filename}")
    except Exception as e:
        logger.error(f"Failed to create filename for {identifier}: {str(e)}")
        raise
    
    site_url = "https://cafette.onrender.com"

    styles = getSampleStyleSheet()

    # ✨ Custom styles
    title_style = ParagraphStyle(
        "CustomTitle",
        parent=styles["Title"],
        alignment=1,  # center
        spaceAfter=20
    )

    normal_style = ParagraphStyle(
        "CustomNormal",
        parent=styles["Normal"],
        spaceAfter=10,
        leading=14
    )
    
    small_style = ParagraphStyle(
        "SmallNormal",
        parent=normal_style,
        fontSize=9,   # Augmenté de 8 à 9 pour meilleure lisibilité
        leading=11,   # Augmenté de 6 à 11 pour meilleur espacement
        spaceAfter=3
    )

    elements = []

    # ✅ ---- LOGO HEADER ----

    def load_logo(path, max_height=2*cm, max_width=8*cm):
        try:
            if path and os.path.exists(path):
                logger.debug(f"Loading logo from: {path}")
                img = Image(path)

                # Get original size
                iw, ih = img.imageWidth, img.imageHeight

                # Scale based on height first
                ratio = max_height / float(ih)
                new_width = iw * ratio
                new_height = max_height

                # If width too large, rescale based on width instead
                if new_width > max_width:
                    ratio = max_width / float(iw)
                    new_width = max_width
                    new_height = ih * ratio

                img.drawWidth = new_width
                img.drawHeight = new_height

                return img
            else:
                logger.warning(f"Logo not found: {path}")
        except Exception as e:
            logger.error(f"Error loading logo {path}: {str(e)}")

        return Spacer(1, max_height)

    school_logo = os.path.join(settings.STATIC_ROOT, "imgs/school-logo.png")
    company_logo = os.path.join(settings.STATIC_ROOT, "imgs/brand/icon.png")
    logger.debug(f"School logo path: {school_logo}, exists: {os.path.exists(school_logo)}")
    logger.debug(f"Company logo path: {company_logo}, exists: {os.path.exists(company_logo)}")
    left_logo = load_logo(school_logo)
    right_logo = load_logo(company_logo)

    page_width = A4[0] - 4 * cm

    logo_table = Table(
        [[left_logo, right_logo]],
        colWidths=[page_width / 2, page_width / 2]
    )

    logo_table.setStyle(TableStyle([
        ("ALIGN", (0, 0), (0, 0), "LEFT"),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))

    elements.append(logo_table)

    # Divider
    elements.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
    elements.append(Spacer(1, 20))

    # ✅ Corrected + bold parent name
    elements.append(Paragraph(
        f"Adressé à : <b>{parent.full_name}</b>",
        normal_style
    ))

    # Minimal vertical space before children section
    elements.append(Spacer(0.1, 0.1))

    # Get children via families relationship
    # ✅ OPTION A: Bypass TenantManager by accessing family IDs directly via the M2M through table
    children_data = []
    seen_student_ids = set()  # ✅ Pour éviter les doublons

    # Get family IDs directly from the many-to-many through table
    # This bypasses TenantManager filtering
    from organizations.models import Family

    family_ids = list(parent.families.through.objects.filter(
        parentprofile_id=parent.id
    ).values_list('family_id', flat=True))

    logger.info(f"Parent {parent.full_name} linked to {len(family_ids)} family IDs: {family_ids}")

    # Now get families using unfiltered manager
    if family_ids:
        families = Family.objects.filter(id__in=family_ids)
        logger.info(f"Retrieved {families.count()} families from IDs")
    else:
        families = Family.objects.none()
        logger.warning(f"No family IDs found for parent {parent.full_name}")

    for family in families:
        # Similarly, bypass TenantManager for students
        from organizations.models import StudentProfile

        student_ids = list(family.students.through.objects.filter(
            family_id=family.id
        ).values_list('studentprofile_id', flat=True))

        students = StudentProfile.objects.filter(id__in=student_ids) if student_ids else StudentProfile.objects.none()
        logger.info(f"  Family '{family.name}' has {students.count()} students")

        for student in students:
            # ✅ Vérifier si l'étudiant a déjà été ajouté (éviter doublons)
            if student.id in seen_student_ids:
                logger.debug(f"    Skipping duplicate: {student.full_name} (already added)")
                continue

            if hasattr(student, 'card_account') and student.card_account:
                card = student.card_account
                children_data.append({
                    'name': student.full_name,
                    'card_number': card.formatted_card_number
                })
                seen_student_ids.add(student.id)  # ✅ Marquer comme ajouté
                logger.debug(f"    Added child: {student.full_name} - {card.formatted_card_number}")
            else:
                logger.warning(f"    Student {student.full_name} has no card_account")

    logger.info(f"Found {len(children_data)} unique children with cards for parent {parent.full_name}")

    if children_data:
        # ✅ AMÉLIORATION: Hauteur adaptative selon le nombre d'enfants
        max_width = A4[0] - 4*cm  # page width minus margins
        column_width = max_width / 2

        num_children = len(children_data)
        num_rows = (num_children + 1) // 2  # ceil division

        # Hauteur minimum par ligne pour garantir la lisibilité
        min_row_height = 0.8*cm  # Minimum pour que le texte soit lisible
        row_height = min_row_height

        # Build table cells - Sans KeepInFrame pour éviter le shrinking
        children_cells = []
        for child in children_data:
            # Utiliser directement Paragraph sans KeepInFrame
            para = Paragraph(
                f"Enfant : <b>{child['name']}</b><br/>Carte : <b>{child['card_number']}</b>",
                small_style
            )
            children_cells.append(para)

        # Arrange cells in rows, 2 per row
        rows = []
        for i in range(0, len(children_cells), 2):
            left = children_cells[i]
            right = children_cells[i+1] if i+1 < len(children_cells) else ''
            rows.append([left, right])

        # Create table - Sans rowHeights fixe pour permettre l'adaptation
        children_table = Table(rows, colWidths=[column_width, column_width])

        # Style the table
        children_table.setStyle(TableStyle([
            ('VALIGN', (0,0), (-1,-1), 'TOP'),
            ('ALIGN', (0,0), (-1,-1), 'LEFT'),
            ('LEFTPADDING', (0,0), (-1,-1), 5),
            ('RIGHTPADDING', (0,0), (-1,-1), 5),
            ('TOPPADDING', (0,0), (-1,-1), 5),
            ('BOTTOMPADDING', (0,0), (-1,-1), 5),
            # Ajouter des bordures subtiles pour séparer visuellement
            ('LINEBELOW', (0,0), (-1,-1), 0.5, colors.lightgrey),
        ]))

        elements.append(children_table)

    else:
        # Parent has no children, show placeholder
        elements.append(Paragraph("<i>Aucun enfant associé</i>", small_style))

    elements.append(Spacer(1, 5))


    # ✅ ---- MAIN CONTENT ----
    elements.append(Paragraph(
        "Invitation à rejoindre la plateforme",
        title_style
    ))

    elements.append(Paragraph("Cher Parent,", normal_style))

    elements.append(Paragraph(
        "Nous avons le plaisir de vous inviter à rejoindre la plateforme de "
        "<b>La Cafête</b> <i>by L’Escale Africaine</i>, de Cours Lumière."
        " Un espace dédié au suivi et à la gestion du compte buvette de votre enfant.",
        normal_style
    ))

    elements.append(Paragraph(
        "Grâce à cette plateforme, vous pourrez :",
        normal_style
    ))

    bullet_list = ListFlowable([
        ListItem(Paragraph("Suivre les habitudes alimentaires de votre enfant", normal_style)),
        ListItem(Paragraph("Gérer sa carte facilement", normal_style)),
        ListItem(Paragraph("Effectuer des recharges en toute sécurité", normal_style)),
    ], bulletType='bullet')

    elements.append(bullet_list)
    elements.append(Spacer(1, 15))

    elements.append(Paragraph("<b>Vos identifiants de connexion :</b>", normal_style))

    elements.append(Paragraph(f"Identifiant : <b>{identifier}</b>", normal_style))
    elements.append(Paragraph(f"Mot de passe : <b>{password}</b>", normal_style))
    elements.append(Paragraph(f"Line du site : <b>{site_url}</b>", normal_style))

    elements.append(Spacer(1, 15))

    elements.append(Paragraph(
        "Veuillez utiliser ces informations pour vous connecter à votre espace parent.",
        normal_style
    ))

    elements.append(Paragraph(
        "Pour des raisons de sécurité, nous vous recommandons de modifier votre mot de passe "
        "lors de votre première connexion.",
        normal_style
    ))

    elements.append(Spacer(1, 20))

    elements.append(Paragraph(
        "Nous vous remercions de votre confiance et restons à votre disposition pour toute assistance.",
        normal_style
    ))

    elements.append(Paragraph(
        "<i>L’équipe de L’Escale Africaine</i>",
        normal_style
    ))

    # ✅ Build PDF
    try:
        pdf = SimpleDocTemplate(
            filename,
            pagesize=A4,
            rightMargin=2 * cm,
            leftMargin=2 * cm,
            topMargin=2 * cm,
            bottomMargin=2 * cm
        )

        pdf.build(elements)
        logger.info(f"PDF generated successfully: {filename}")

        if os.path.exists(filename):
            file_size = os.path.getsize(filename)
            logger.info(f"PDF file size: {file_size} bytes")
            if file_size == 0:
                logger.error(f"Generated PDF is empty: {filename}")
                raise ValueError("Generated PDF is empty")
        else:
            logger.error(f"PDF file not created: {filename}")
            raise FileNotFoundError(f"PDF file not created: {filename}")

        return filename

    except Exception as e:
        logger.error(f"Failed to build PDF {filename}: {str(e)}", exc_info=True)
        raise


def generate_cardholder_invitation_pdf(identifier, password, cardholder):
    import logging
    logger = logging.getLogger(__name__)

    import os
    from django.conf import settings
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle,
        HRFlowable, KeepTogether
    )
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm

    from cafette.context import set_current_organization

    # ✅ Set tenant context
    if cardholder.organization:
        set_current_organization(cardholder.organization)
        logger.info(f"Set organization context to: {cardholder.organization.name}")
    else:
        logger.warning(f"{cardholder} has no organization!")

    # ✅ File setup
    try:
        folder = os.path.join(settings.MEDIA_ROOT, "cardholder_invitations")
        os.makedirs(folder, exist_ok=True)

        filename = os.path.join(
            folder,
            f"{identifier}_{cardholder.last_name}_{cardholder.first_name}.pdf"
        )
        logger.info(f"Generating PDF: {filename}")
    except Exception as e:
        logger.error(f"Failed to create filename for {identifier}: {str(e)}")
        raise

    site_url = "https://cafette.onrender.com"

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "CustomTitle",
        parent=styles["Title"],
        alignment=1,
        spaceAfter=20
    )

    normal_style = ParagraphStyle(
        "CustomNormal",
        parent=styles["Normal"],
        spaceAfter=10,
        leading=14
    )

    elements = []

    # ✅ LOGO LOADER
    def load_logo(path, max_height=2*cm, max_width=8*cm):
        try:
            if path and os.path.exists(path):
                img = Image(path)
                iw, ih = img.imageWidth, img.imageHeight

                ratio = max_height / float(ih)
                new_width = iw * ratio
                new_height = max_height

                if new_width > max_width:
                    ratio = max_width / float(iw)
                    new_width = max_width
                    new_height = ih * ratio

                img.drawWidth = new_width
                img.drawHeight = new_height

                return img
        except Exception as e:
            logger.error(f"Error loading logo {path}: {str(e)}")

        return Spacer(1, max_height)

    school_logo = os.path.join(settings.STATIC_ROOT, "imgs/school-logo.png")
    company_logo = os.path.join(settings.STATIC_ROOT, "imgs/brand/icon.png")

    left_logo = load_logo(school_logo)
    right_logo = load_logo(company_logo)

    page_width = A4[0] - 4 * cm

    logo_table = Table(
        [[left_logo, right_logo]],
        colWidths=[page_width / 2, page_width / 2]
    )

    logo_table.setStyle(TableStyle([
        ("ALIGN", (0, 0), (0, 0), "LEFT"),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
    ]))

    elements.append(logo_table)
    elements.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
    elements.append(Spacer(1, 20))

    # ✅ Recipient
    elements.append(Paragraph(
        f"Adressé à : <b>{cardholder.full_name}</b>",
        normal_style
    ))

    elements.append(Spacer(1, 10))

    # ✅ Card info
    if hasattr(cardholder, "card_account") and cardholder.card_account:
        elements.append(Paragraph(
            f"Numéro de carte : <b>{cardholder.card_account.formatted_card_number}</b>",
            normal_style
        ))

    elements.append(Spacer(1, 20))

    # ✅ Title + intro
    elements.append(Paragraph(
        "Invitation à rejoindre la plateforme",
        title_style
    ))

    elements.append(Paragraph("Bonjour,", normal_style))

    elements.append(Paragraph(
        "Nous avons le plaisir de vous inviter à rejoindre la plateforme "
        "<b>La Cafête</b> <i>by L’Escale Africaine</i>.",
        normal_style
    ))

    elements.append(Paragraph(
        "Cette plateforme vous permet de gérer votre compte et votre carte facilement.",
        normal_style
    ))

    elements.append(Spacer(1, 15))

    # ✅ QR IMAGE (from static)
    from reportlab.platypus import Image as RLImage

    # QR
    qr_path = os.path.join(settings.STATIC_ROOT, "imgs/brand/link-qr-code.png")
    qr_image = RLImage(qr_path)
    qr_image.drawHeight = 5 * cm
    qr_image.drawWidth = 5 * cm

    # Left content
    credentials_content = [
        [Paragraph("<b>Vos identifiants de connexion :</b>", normal_style)],
        [Spacer(1, 10)],
        [Paragraph(f"Identifiant : <b>{identifier}</b>", normal_style)],
        [Paragraph(f"Mot de passe : <b>{password}</b>", normal_style)],
        [Paragraph(f"Lien du site : <b>{site_url}</b>", normal_style)],
    ]

    left_table = Table(credentials_content, colWidths=[page_width * 0.6])

    # Main table (left + QR)
    credentials_table = Table(
        [[left_table, qr_image]],
        colWidths=[page_width * 0.6, page_width * 0.4]
    )

    credentials_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
    ]))

    elements.append(credentials_table)

    elements.append(Spacer(1, 20))

    elements.append(Paragraph(
        "Veuillez modifier votre mot de passe lors de votre première connexion.",
        normal_style
    ))

    elements.append(Spacer(1, 20))

    elements.append(Paragraph(
        "Nous restons à votre disposition pour toute assistance.",
        normal_style
    ))

    elements.append(Paragraph(
        "<i>L’équipe de L’Escale Africaine</i>",
        normal_style
    ))

    # ✅ Build PDF
    try:
        pdf = SimpleDocTemplate(
            filename,
            pagesize=A4,
            rightMargin=2 * cm,
            leftMargin=2 * cm,
            topMargin=2 * cm,
            bottomMargin=2 * cm
        )

        pdf.build(elements)
        logger.info(f"PDF generated successfully: {filename}")
        return filename

    except Exception as e:
        logger.error(f"Failed to build PDF {filename}: {str(e)}", exc_info=True)
        raise
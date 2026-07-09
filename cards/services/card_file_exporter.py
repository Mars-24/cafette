import os
import zipfile
from io import BytesIO

from django.core.files.base import ContentFile
from .card_file_generator import generate_card_pdf


def export_cards_as_zip(cards_queryset, zip_name="cards_export.zip"):
    """
    Structured export:

    students/<EducationLevel>/<ClassroomName>/card_xxx.pdf
    employees/card_xxx.pdf
    others/card_xxx.pdf
    """

    buffer = BytesIO()

    # Correct related names based on your error
    cards_queryset = cards_queryset.select_related(
        "organization",
        "student__classroom",
        "employee",
    )

    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:

        for card in cards_queryset:

            # -----------------------------
            # STUDENTS
            # -----------------------------
            if card.holder_type == card.HolderType.STUDENT and hasattr(card, "student"):

                student_profile = card.student

                if student_profile and student_profile.classroom:

                    classroom = student_profile.classroom

                    education_level = classroom.get_education_level_display()

                    safe_level = education_level.replace(" ", "_")
                    safe_classroom = classroom.name.replace(" ", "_")

                    folder_path = f"students/{safe_level}/{safe_classroom}"

                else:
                    folder_path = "students/unassigned"

            # -----------------------------
            # EMPLOYEES
            # -----------------------------
            elif card.holder_type == card.HolderType.EMPLOYEE:
                folder_path = "employees"

            # -----------------------------
            # OTHERS
            # -----------------------------
            else:
                folder_path = "others"

            # -----------------------------
            # Ensure PDF exists
            # -----------------------------
            if not card.card_file or not os.path.exists(card.card_file.path):
                pdf = generate_card_pdf(card)
                card.card_file.save(pdf.name, pdf, save=True)

            card.card_file.open("rb")
            pdf_bytes = card.card_file.read()
            card.card_file.close()

            zip_path = f"{folder_path}/card_{card.card_number}.pdf"

            zip_file.writestr(zip_path, pdf_bytes)

    buffer.seek(0)

    return ContentFile(buffer.read(), name=zip_name)



# Generated manually — annulation vente via status + métadonnées.

from django.db import migrations, models


def sync_canceled_status_from_notes(apps, schema_editor):
    Sale = apps.get_model('stores', 'Sale')
    for sale in Sale.objects.filter(notes__icontains='ANNUL').iterator():
        status = (sale.status or '').strip().lower()
        if status not in ('cancelled', 'canceled'):
            sale.status = 'cancelled'
            sale.save(update_fields=['status'])


class Migration(migrations.Migration):

    dependencies = [
        ('stores', '0020_alter_reservation_store'),
    ]

    operations = [
        migrations.AddField(
            model_name='sale',
            name='canceled_at',
            field=models.DateTimeField(
                blank=True,
                null=True,
                verbose_name='Canceled At',
            ),
        ),
        migrations.AddField(
            model_name='sale',
            name='canceled_by_name',
            field=models.CharField(
                blank=True,
                default='',
                max_length=255,
                verbose_name='Canceled By',
            ),
        ),
        migrations.RunPython(
            sync_canceled_status_from_notes,
            migrations.RunPython.noop,
        ),
    ]

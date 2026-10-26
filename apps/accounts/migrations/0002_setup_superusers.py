from django.db import migrations
from django.contrib.auth.hashers import make_password


def setup_superusers(apps, schema_editor):
    CustomUser = apps.get_model('accounts', 'CustomUser')

    # 1. Promote zealousgoldmind37@gmail.com if present
    user = CustomUser.objects.filter(email__iexact='zealousgoldmind37@gmail.com').first()
    if user:
        user.is_superuser = True
        user.is_staff = True
        user.save()

    # 2. Ensure admin@edupredict.com exists with known super admin credentials
    admin_user = CustomUser.objects.filter(email__iexact='admin@edupredict.com').first()
    if admin_user:
        admin_user.is_superuser = True
        admin_user.is_staff = True
        admin_user.password = make_password('AdminEduPredict2025!')
        admin_user.save()
    else:
        CustomUser.objects.create(
            email='admin@edupredict.com',
            first_name='Platform',
            last_name='SuperAdmin',
            is_superuser=True,
            is_staff=True,
            is_active=True,
            password=make_password('AdminEduPredict2025!'),
        )


def reverse_superusers(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(setup_superusers, reverse_superusers),
    ]

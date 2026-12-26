import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ('catalog', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Booking',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('seminar_date', models.DateField(verbose_name='Дата начала семинара')),
                ('seminar_time', models.TimeField(verbose_name='Предпочтительное время начала')),
                ('payment_method', models.CharField(choices=[('cash', 'Наличные'), ('card', 'Банковская карта')], max_length=4, verbose_name='Способ оплаты')),
                ('status', models.CharField(choices=[('new', 'Новая'), ('scheduled', 'Семинар назначен'), ('completed', 'Семинар завершен')], default='new', max_length=9, verbose_name='Статус')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('first_admin_status_change_at', models.DateTimeField(blank=True, null=True)),
                ('room', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='bookings', to='catalog.roomoption')),
                ('user', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='bookings', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'ordering': ['-created_at', '-pk'],
                'indexes': [models.Index(fields=['user', 'created_at'], name='booking_user_created'), models.Index(fields=['status', 'seminar_date'], name='booking_status_date'), models.Index(fields=['room', 'seminar_date'], name='booking_room_date')],
                'constraints': [models.CheckConstraint(condition=models.Q(('status__in', ['new', 'scheduled', 'completed'])), name='booking_valid_status'), models.CheckConstraint(condition=models.Q(('payment_method__in', ['cash', 'card'])), name='booking_valid_payment')],
            },
        ),
    ]

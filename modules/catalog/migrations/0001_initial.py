from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [migrations.CreateModel(name='RoomOption', fields=[
        ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
        ('code', models.CharField(max_length=32, unique=True, verbose_name='Код')),
        ('name', models.CharField(max_length=100, verbose_name='Наименование')),
    ])]

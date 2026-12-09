from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('transactions', '0007_alter_dividend_profit_source'),
    ]

    operations = [
        migrations.AddField(
            model_name='transaction',
            name='savings_account',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='transactions', to='transactions.savingsaccount'),
        ),
    ]

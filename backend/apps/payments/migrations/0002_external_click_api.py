from django.db import migrations, models


class Migration(migrations.Migration):
    """Replace the direct Click SHOP-API fields with those of the external Click API."""

    dependencies = [("payments", "0001_initial")]

    operations = [
        migrations.DeleteModel(name="ClickTransaction"),
        migrations.RemoveField(model_name="payment", name="merchant_trans_id"),
        migrations.RemoveField(model_name="payment", name="provider_payment_id"),
        migrations.RenameField(model_name="payment", old_name="provider_trans_id", new_name="provider_order_id"),
        migrations.AlterField(
            model_name="payment", name="provider_order_id",
            field=models.CharField(blank=True, help_text="Order id issued by the Click API", max_length=64, null=True, unique=True),
        ),
        migrations.AddField(
            model_name="payment", name="external_service_id",
            field=models.CharField(blank=True, help_text="Identifier sent to the Click API", max_length=64),
        ),
        migrations.AddField(model_name="payment", name="payment_url", field=models.URLField(blank=True, max_length=1000)),
        migrations.AddField(model_name="payment", name="provider_response", field=models.JSONField(blank=True, default=dict)),
    ]

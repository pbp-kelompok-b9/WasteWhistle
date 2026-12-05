from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [("reporting", "0003_report_is_resolved")]
    operations = [
        migrations.CreateModel(
            name="ReportPhoto",
            fields=[
                ("report", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, primary_key=True, related_name="evidence", serialize=False, to="reporting.report")),
                ("jpeg", models.BinaryField()),
            ],
        ),
    ]

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0007_servicellmconfig_openai_auto_route_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="userprofile",
            name="preferred_language",
            field=models.CharField(
                default="en",
                help_text="UI language: en (English) or uk (Ukrainian).",
                max_length=8,
            ),
        ),
    ]

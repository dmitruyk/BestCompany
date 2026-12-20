from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("ideas", "0021_directordiscussion_topic_textfield"),
    ]

    operations = [
        migrations.AddField(
            model_name="companytask",
            name="execution_mode",
            field=models.CharField(
                choices=[
                    ("standard", "Standard"),
                    ("web_research", "Web research"),
                    ("research_synthesis", "Research synthesis"),
                ],
                default="standard",
                help_text="web_research runs internet search; research_synthesis merges a group.",
                max_length=30,
            ),
        ),
        migrations.AddField(
            model_name="companytask",
            name="investigation_group_id",
            field=models.UUIDField(
                blank=True,
                db_index=True,
                help_text="Links parallel research tasks and their synthesis task.",
                null=True,
            ),
        ),
    ]

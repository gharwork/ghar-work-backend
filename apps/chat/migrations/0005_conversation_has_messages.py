from django.db import migrations, models


def mark_existing_conversations(apps, schema_editor):
    db = schema_editor.connection.alias
    conversation = apps.get_model("chat", "Conversation")
    ciphertext = apps.get_model("chat", "Ciphertext")
    recipient_copies = ciphertext.objects.using(db).filter(
        conversation_id=models.OuterRef("pk"), envelope__copy="recipient",
    )
    conversation.objects.using(db).filter(
        models.Exists(recipient_copies), booking__isnull=True,
    ).update(has_messages=True)


class Migration(migrations.Migration):
    dependencies = [("chat", "0004_inboxdevice")]

    operations = [
        migrations.AddField(
            model_name="conversation", name="has_messages", field=models.BooleanField(default=False),
        ),
        migrations.RunPython(mark_existing_conversations, migrations.RunPython.noop),
    ]

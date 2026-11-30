import os
from io import StringIO
from unittest.mock import patch

from django.core.management import CommandError, call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import SimpleTestCase, TransactionTestCase, override_settings
from rest_framework.test import APIClient


class DeploymentScopeTests(SimpleTestCase):
    def test_only_matched_release_environments_can_apply_migrations(self):
        for environment, branch, target, applies in (
            ("development", "develop", "preview", True),
            ("production", "main", "preview", False),
            ("production", "main", "production", True),
            ("development", "feature/example", "preview", False),
            ("development", "", "", False),
        ):
            with self.subTest(environment=environment, branch=branch):
                with override_settings(ENVIRONMENT=environment), patch.dict(os.environ, {"VERCEL_GIT_COMMIT_REF": branch, "VERCEL_ENV": target}):
                    with patch("apps.common.management.commands.prepare_deploy.call_command") as migrate:
                        call_command("prepare_deploy", stdout=StringIO(), verbosity=0)
                self.assertEqual(migrate.call_count, 2 if applies else 1)
                self.assertTrue(migrate.call_args.kwargs["check_unapplied"])
                if applies:
                    self.assertNotIn("check_unapplied", migrate.call_args_list[0].kwargs)

    def test_mismatched_branch_cannot_ship_the_wrong_database(self):
        for branch, environment in (("main", "development"), ("develop", "production")):
            with override_settings(ENVIRONMENT=environment), patch.dict(os.environ, {"VERCEL_GIT_COMMIT_REF": branch}):
                with self.assertRaises(CommandError):
                    call_command("prepare_deploy", stdout=StringIO(), verbosity=0)

    @override_settings(ENVIRONMENT="development")
    @patch.dict(os.environ, {"VERCEL_GIT_COMMIT_REF": "develop"})
    def test_migration_failure_fails_the_build(self):
        with patch("apps.common.management.commands.prepare_deploy.call_command", side_effect=RuntimeError("migration failed")):
            with self.assertRaisesMessage(RuntimeError, "migration failed"):
                call_command("prepare_deploy", stdout=StringIO(), verbosity=0)


@override_settings(ENVIRONMENT="development", DEBUG=False)
class AuthSchemaDeploymentTests(TransactionTestCase):
    def test_develop_build_migrates_existing_profiles_and_restores_google_auth(self):
        from apps.accounts.models import User
        from apps.roles.models import Role

        client = APIClient(raise_request_exception=False)
        executor = MigrationExecutor(connection)
        latest = executor.loader.graph.leaf_nodes()
        try:
            executor.migrate([("profiles", "0001_initial")])
            old_apps = executor.loader.project_state([("profiles", "0001_initial")]).apps
            profiles = {}
            for index, role in enumerate(("CUSTOMER", "WORKER")):
                user = User.objects.create_user(
                    email=f"{role.lower()}@example.invalid", google_id=role.lower(),
                    role=Role.objects.create(role_key=role, role_display_name=role),
                )
                fields = {"user_id": user.pk, "first_name": "Synthetic", "last_name": "Existing"}
                if role == "WORKER":
                    fields["cnic_number"] = "35202-1111111-2"
                model = old_apps.get_model("profiles", role.title() + "Profile")
                profiles[role] = model.objects.create(**fields).pk

            def claims(token, *args, **kwargs):
                return {"sub": token, "email": f"{token}@example.invalid", "email_verified": True}

            with patch("apps.accounts.views.google_auth_view.id_token.verify_oauth2_token", side_effect=claims), patch("apps.accounts.views.google_auth_view.config", return_value="synthetic-client"):
                # SELECT 1 health succeeds even though these profile queries fail.
                self.assertEqual(client.get("/").status_code, 200)
                with self.assertLogs("apps.common.api_exception_handler", level="ERROR"):
                    for token in ("customer", "worker", "new-user"):
                        failure = client.post("/api/v1/auth/google/", {"id_token": token, "role_key": "CUSTOMER"})
                        self.assertEqual(failure.status_code, 500)
                        self.assertEqual(failure.data["message"], "An unexpected error occurred. Please try again later.")
                    self.assertEqual(client.get("/api/v1/profiles/workers/0/").status_code, 500)

                with patch.dict(os.environ, {"VERCEL_GIT_COMMIT_REF": "develop"}):
                    call_command("prepare_deploy", stdout=StringIO(), verbosity=0)
                    call_command("prepare_deploy", stdout=StringIO(), verbosity=0)

                for role in ("CUSTOMER", "WORKER"):
                    client.credentials()
                    login = client.post("/api/v1/auth/google/", {"id_token": role.lower()})
                    self.assertEqual(login.status_code, 200)
                    result = login.data["data"]
                    self.assertEqual(result["user"][f"{role.lower()}_profile_id"], profiles[role])
                    self.assertEqual(result["user"]["onboarding_step"], "complete_profile")
                    client.credentials(HTTP_AUTHORIZATION="Bearer " + result["tokens"]["access"])
                    self.assertEqual(client.get("/api/v1/auth/me/").status_code, 200)
                    profile = client.get(f"/api/v1/profiles/{role.lower()}s/{profiles[role]}/")
                    self.assertEqual(profile.status_code, 200)
                    self.assertEqual(profile.data["data"]["first_name"], "Synthetic")
                    self.assertEqual(profile.data["data"]["address_line"], "")
                    self.assertEqual(profile.data["data"]["city"], "")
                    updated = client.patch(f"/api/v1/profiles/{role.lower()}s/{profiles[role]}/",
                                           {"latitude": 31, "longitude": 74}, format="json")
                    self.assertEqual(updated.status_code, 200)
                    self.assertEqual(client.get("/api/v1/auth/me/").data["data"]["onboarding_step"], "ready")

                client.credentials()
                for token, expected_status in (("new-user", 201), ("fresh-user", 201)):
                    login = client.post("/api/v1/auth/google/", {"id_token": token, "role_key": "CUSTOMER"})
                    self.assertEqual(login.status_code, expected_status)
                    self.assertEqual(login.data["data"]["user"]["onboarding_step"], "complete_profile")
                self.assertEqual(client.get("/api/v1/profiles/workers/0/").status_code, 404)
        finally:
            MigrationExecutor(connection).migrate(latest)

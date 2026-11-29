# Django deployment

The frontend and backend remain separate repositories and Vercel projects.

Vercel runs `python manage.py prepare_deploy` after installing dependencies and
before publishing the backend. On Git branch `develop` with
`ENVIRONMENT=development`, it applies pending migrations and checks none remain.
Migration failures fail the build. Other branches and production settings only
check migrations; apply those through the normal release process first.
`VERCEL_GIT_COMMIT_REF` must be available in the Vercel build environment.

Do not run migrations from request handlers or application startup. Vercel's
Django integration collects static files separately.

## November 6 Google login failure

Profile migration `0002_customerprofile_address_line_customerprofile_city_and_more`
adds `address_line` and `city` to both profile tables. Deploying the updated
models/serializer without this migration makes Google login and signup return
500 when serializing account profile references. Even accounts without profiles
hit the missing columns. Root health still returns 200 because it uses SELECT 1.

The failure was reproduced against an isolated database at profiles migration
0001. The development build command restores Google signup, returning customer
and worker login, account/profile reads and preserves existing profile values.
It also applies the pending chat migration from the preceding release.

After deployment, a read-only request to `/api/v1/profiles/workers/0/` must return
the JSON 404 `Worker profile not found.`, not 500. ID zero is not a real profile.
This probe exercises the profile schema without exposing account data. A real
Google session is still needed to confirm provider-to-dashboard behavior.

Marketplace release: migrations for worker services, direct chat threads and direct job listings are additive and run automatically on deploy.

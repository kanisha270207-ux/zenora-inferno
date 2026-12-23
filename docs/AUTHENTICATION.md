# Authentication set-up

**You do not need this page to use the app.** `SIGN_IN` in `.env` chooses how people sign in:

| Value | Behaviour |
|---|---|
| `open` (default on a computer) | Any email and password works, and people pick Student, Researcher or Administrator themselves. Nothing is checked. For demos only |
| `accounts` | Built-in accounts with scrypt-hashed passwords. The first one is the administrator. Emails are not verified |
| `firebase` | Google and verified email, set up below. Required in production |

The server refuses to start in production with `open` or `accounts`. For the steps below, add `SIGN_IN=firebase`.

## 1. Create the Firebase project

1. Go to https://console.firebase.google.com and choose **Create a project**. Analytics is not needed.
2. In **Project settings, General, Your apps**, add a **Web app**. Skip hosting.
3. Copy these values into `.env`:

| Firebase shows | `.env` name |
|---|---|
| `projectId` | `FIREBASE_PROJECT_ID` |
| `apiKey` | `FIREBASE_API_KEY` |
| `authDomain` | `FIREBASE_AUTH_DOMAIN` |
| `appId` | `FIREBASE_APP_ID` |

These four are sent to the browser. That is how Firebase works: they name the project and grant nothing.

## 2. Turn on the sign-in methods

In **Authentication, Sign-in method**:

1. Enable **Email/Password**. Leave "Email link" off.
2. Enable **Google**, choose a support email and save. Firebase creates the Google OAuth client for you.

In **Authentication, Settings**:

1. **Authorized domains:** keep `localhost` for development and add your live domain.
2. **User account linking:** keep **Link accounts that use the same email**. This is what prevents duplicates.
3. **Password policy:** set the minimum length to 10 and require it. The app already asks for this; the policy enforces it.
4. **User actions:** keep **Email enumeration protection** on.

In **Authentication, Templates**, set the sender name for verification and reset emails to ZENORA INFERNO.

## 3. Google Cloud OAuth

Open https://console.cloud.google.com and select the same project.

1. In **Google Auth Platform, Branding**, set the app name, logo, support email, and links to `/terms` and `/privacy` on your domain. Add your domain under authorised domains.
2. In **Audience**, choose **External**. While it is in testing, only listed test users can sign in. Choose **Publish app** when you are ready. This app asks only for name, email and picture, which are basic scopes.
3. In **Clients**, open the web client Firebase created. **Authorised JavaScript origins** should list `http://localhost`, `http://localhost:5000`, your `authDomain` and your live domain. **Authorised redirect URIs** should include `https://YOUR_AUTH_DOMAIN/__/auth/handler`.
4. In **APIs & Services, Credentials**, restrict the browser API key to your own websites and to the Identity Toolkit and Token Service APIs.

If a browser blocks the pop-up, the app falls back to a redirect. Some browsers block that too unless `authDomain` is on your own domain. Firebase documents this under "Best practices for signInWithRedirect".

## 4. Make an administrator

Outside `open` mode, nobody can choose administrator in the app. Do one of these:

- Put the email in `ADMIN_EMAILS`, restart, and sign in with that verified email.
- After the person has signed in once, run `python -m app.cli make-admin person@example.org` from `backend/`.

Administrators can then promote others under Administration.

## How it works

1. The browser signs in with Firebase and gets an ID token that lasts one hour.
2. It posts the token once to `POST /api/v1/auth/session`.
3. The backend checks the signature against Google's certificates, plus the project, issuer and expiry. It also requires a verified email.
4. It creates or finds the profile and sets a random session cookie: HttpOnly, SameSite=Lax, and Secure in production. The database keeps only a SHA-256 hash.
5. Signing out revokes the session on the server and signs out of Firebase.

| Situation | What happens |
|---|---|
| Same email by password and Google | Firebase links them, so it stays one account |
| Same email under a different Firebase identity | Refused with an explanation. Accounts are never merged silently |
| Adding Google or a password later | Settings, Sign-in methods |
| Email not confirmed | No session until it is |
| Pop-up closed or blocked | A plain message, and nothing is created |
| Account disabled | Sessions end at once and sign-in is refused |

Passwords never reach this application. Google access tokens are not stored.

## Account types

| | Individual | Student | Researcher | Organisation | Administrator |
|---|---|---|---|---|---|
| Simulations, maps, predictions, copilot | Yes | Yes | Yes | Yes | Yes |
| Experiments, reports, exports | | Yes | Yes | Yes | Yes |
| Upload data and train models | | | Yes | Yes | Yes |
| Team and shared experiments | | | | Yes | Yes |
| Manage users | | | | | Yes |

The API enforces these rules, not only the menu. The brief does not say how someone qualifies as a Researcher, so people can currently choose Individual, Researcher or Organisation themselves. If that access should be approved, remove `researcher` from `SelfServiceAccount` in `backend/app/schemas/requests.py` and let administrators grant it.

"""Locust performance test for the SIMARU Postman functional-test collection.

Only the endpoints listed in `postman_collection.json` are exercised.

Safe default:
- Password-reset email delivery is disabled to avoid repeatedly sending SMTP email.
- Enable that single side-effect test explicitly with:
    SIMARU_ENABLE_RESET_EMAIL_TASK=true
    SIMARU_RESET_EMAIL=<controlled-test-mailbox>

Environment overrides:
- SIMARU_BASE_URL (default: http://localhost/pbl-perpus-cihuyyy)
- SIMARU_ADMIN_USERNAME (default: ADMIN001)
- SIMARU_ADMIN_PASSWORD (default: @Dmin123)
- SIMARU_ENABLE_RESET_EMAIL_TASK (default: false)
- SIMARU_RESET_EMAIL (required when email task is enabled)
"""

from __future__ import annotations

import os
from collections.abc import Collection

from locust import HttpUser, between, task
from locust.exception import StopUser
from requests import Response


BASE_URL = os.getenv("SIMARU_BASE_URL", "http://localhost/pbl-perpus-cihuyyy").rstrip("/")
ADMIN_USERNAME = os.getenv("SIMARU_ADMIN_USERNAME", "ADMIN001")
ADMIN_PASSWORD = os.getenv("SIMARU_ADMIN_PASSWORD", "@Dmin123")
RESET_EMAIL = os.getenv("SIMARU_RESET_EMAIL", "")
ENABLE_RESET_EMAIL_TASK = os.getenv("SIMARU_ENABLE_RESET_EMAIL_TASK", "false").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}


def expect_status(response: Response, accepted_statuses: Collection[int]) -> bool:
    """Mark a request as failed when its HTTP status is outside the Postman assertion."""
    if response.status_code not in accepted_statuses:
        expected = ", ".join(str(code) for code in sorted(accepted_statuses))
        response.failure(f"Expected HTTP status [{expected}], received {response.status_code}")
        return False
    return True


def expect_text(response: Response, required_text: str) -> bool:
    """Apply the HTML-content assertion present in the Postman collection."""
    if required_text not in response.text:
        response.failure(f"Response body does not contain required text: {required_text!r}")
        return False
    return True


def expect_json(response: Response) -> bool:
    """Apply the JSON assertion present in the Postman collection."""
    try:
        response.json()
    except ValueError:
        response.failure("Response body is not valid JSON")
        return False
    return True


class AdminReadOnlyUser(HttpUser):
    """Authenticated admin traffic: login once, then exercise read-only admin endpoints."""

    host = BASE_URL
    wait_time = between(1, 3)
    weight = 4

    def on_start(self) -> None:
        login_passed = False
        with self.client.post(
            "/auth/login/signin",
            data={
                "username": ADMIN_USERNAME,
                "password": ADMIN_PASSWORD,
                "cf-turnstile-response": "",
            },
            name="GROUP-5-TC-FUN-LG-01 Login Admin untuk Session Cookie",
            allow_redirects=False,
            catch_response=True,
        ) as response:
            login_passed = expect_status(response, {200, 302})

        if not login_passed:
            # Prevent unauthenticated requests from polluting admin-endpoint statistics.
            raise StopUser()

    @task(3)
    def list_users(self) -> None:
        with self.client.get(
            "/admin/user/index",
            name="GROUP-5-TC-FUN-MU-01 Tampilkan Daftar Pengguna",
            allow_redirects=False,
            catch_response=True,
        ) as response:
            expect_status(response, {200})

    @task(2)
    def filter_active_users(self) -> None:
        with self.client.get(
            "/admin/user/index",
            params={"status": "Active"},
            name="GROUP-5-TC-FUN-MU-02 Filter Pengguna Berstatus Active",
            allow_redirects=False,
            catch_response=True,
        ) as response:
            expect_status(response, {200})

    @task(2)
    def filter_student_users(self) -> None:
        with self.client.get(
            "/admin/user/index",
            params={"type": "Mahasiswa"},
            name="GROUP-5-TC-FUN-MU-04 Filter Pengguna Berdasarkan Role Mahasiswa",
            allow_redirects=False,
            catch_response=True,
        ) as response:
            expect_status(response, {200})

    @task(2)
    def search_users(self) -> None:
        with self.client.get(
            "/admin/user/index",
            params={"search": "sello"},
            name="GROUP-5-TC-FUN-MU-05 Mencari pengguna berdasarkan nama",
            allow_redirects=False,
            catch_response=True,
        ) as response:
            expect_status(response, {200})

    @task(2)
    def view_admin_dashboard(self) -> None:
        with self.client.get(
            "/admin/dashboard/index",
            name="GROUP-5-TC-FUN-DA-01 Tampilkan Halaman Dashboard Admin",
            allow_redirects=False,
            catch_response=True,
        ) as response:
            expect_status(response, {200})

    @task(2)
    def get_monthly_chart_data(self) -> None:
        with self.client.get(
            "/admin/dashboard/get_chart_data",
            name="GROUP-5-TC-FUN-DA-06 Ambil Grafik Bulanan JSON",
            allow_redirects=False,
            catch_response=True,
        ) as response:
            if expect_status(response, {200}):
                expect_json(response)

    @task(2)
    def get_room_yearly_chart_data(self) -> None:
        with self.client.get(
            "/admin/dashboard/get_barChart_data",
            name="GROUP-5-TC-FUN-DA-07 Ambil Grafik Ruangan Per Tahun JSON",
            allow_redirects=False,
            catch_response=True,
        ) as response:
            if expect_status(response, {200}):
                expect_json(response)


class PasswordResetReadOnlyUser(HttpUser):
    """Public, read-only password-reset pages from the Postman collection."""

    host = BASE_URL
    wait_time = between(1, 3)
    weight = 1

    @task(2)
    def view_forget_password_page(self) -> None:
        with self.client.get(
            "/auth/password/forget",
            name="GROUP-5-TC-FUN-RP-01 Tampilkan Halaman Lupa Password",
            allow_redirects=False,
            catch_response=True,
        ) as response:
            if expect_status(response, {200}):
                expect_text(response, "Lupa password?")

    @task(1)
    def view_successfully_sent_page(self) -> None:
        with self.client.get(
            "/auth/password/successfully_sent",
            name="GROUP-5-TC-FUN-RP-03 Redirect Sukses Setelah Kirim Token",
            allow_redirects=False,
            catch_response=True,
        ) as response:
            expect_status(response, {200})


if ENABLE_RESET_EMAIL_TASK:
    if not RESET_EMAIL:
        raise RuntimeError(
            "SIMARU_RESET_EMAIL is required when SIMARU_ENABLE_RESET_EMAIL_TASK=true. "
            "Use a controlled test mailbox, not a personal or production mailbox."
        )

    class PasswordResetEmailUser(HttpUser):
        """Opt-in side-effect scenario: send a password-reset token through SMTP."""

        host = BASE_URL
        # Deliberately conservative because this endpoint sends email.
        wait_time = between(15, 30)
        weight = 1

        @task
        def send_reset_token(self) -> None:
            with self.client.post(
                "/auth/password/send_token",
                data={"email": RESET_EMAIL},
                name="GROUP-5-TC-FUN-RP-02 Kirim Token Reset Password Email Terdaftar",
                allow_redirects=False,
                catch_response=True,
            ) as response:
                expect_status(response, {200, 302})

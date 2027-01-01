import { expect, test } from '@playwright/test'

test('failed customer login displays the backend authentication error', async ({ page }) => {
  let loginRequestBody = null

  await page.route('**/api/v1/auth/login', async (route) => {
    loginRequestBody = route.request().postDataJSON()

    await route.fulfill({
      status: 401,
      contentType: 'application/json',
      body: JSON.stringify({
        detail: 'Invalid email or password.',
      }),
    })
  })

  await page.goto('/login')

  await page.getByLabel('Email address').fill('customer@example.com')
  await page.locator('#login-password').fill('IncorrectPassword123')
  await page.getByRole('button', { name: 'Login' }).click()

  await expect(page.getByRole('alert')).toContainText(
    'Invalid email or password.',
  )
  await expect(page).toHaveURL(/\/login$/)
  await expect(
    page.getByRole('heading', { name: 'Welcome back' }),
  ).toBeVisible()

  expect(loginRequestBody).toEqual({
    email: 'customer@example.com',
    password: 'IncorrectPassword123',
  })
})

test('expired customer session clears the token and redirects to login', async ({ page }) => {
  let cartRequestAuthorization = null

  await page.addInitScript(() => {
    window.sessionStorage.setItem(
      'leasyt_access_token',
      'expired-customer-token',
    )
  })

  await page.route('**/api/v1/auth/me', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        id: '11111111-1111-4111-8111-111111111111',
        email: 'customer@example.com',
        full_name: 'Demo Customer',
        phone: '9876543210',
        is_active: true,
        email_verified: true,
        created_at: '2026-01-01T00:00:00Z',
      }),
    })
  })

  await page.route('**/api/v1/cart', async (route) => {
    cartRequestAuthorization = route.request().headers().authorization

    await route.fulfill({
      status: 401,
      contentType: 'application/json',
      body: JSON.stringify({
        detail: 'Authentication credentials are no longer valid.',
      }),
    })
  })

  await page.goto('/cart')

  await expect(page).toHaveURL(/\/login$/)
  await expect(
    page.getByRole('heading', { name: 'Welcome back' }),
  ).toBeVisible()

  expect(cartRequestAuthorization).toBe('Bearer expired-customer-token')

  const storedTokens = await page.evaluate(() => ({
    local: window.localStorage.getItem('leasyt_access_token'),
    session: window.sessionStorage.getItem('leasyt_access_token'),
  }))

  expect(storedTokens.local).toBeNull()
  expect(storedTokens.session).toBeNull()
})

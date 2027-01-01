import { expect, test } from '@playwright/test'

test('admin can log in and return to the originally requested orders page', async ({ page }) => {
  let submittedCredentials = null
  const authorizations = {}

  await page.route('**/api/v1/admin/auth/login', async (route) => {
    submittedCredentials = route.request().postDataJSON()

    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        access_token: 'e2e-admin-token',
        token_type: 'bearer',
      }),
    })
  })

  await page.route('**/api/v1/admin/auth/me', async (route) => {
    authorizations.profile = route.request().headers().authorization

    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        id: '44444444-4444-4444-8444-444444444444',
        email: 'admin@example.com',
        full_name: 'E2E Administrator',
        is_active: true,
        roles: ['super_admin'],
      }),
    })
  })

  await page.route('**/api/v1/admin/notifications**', async (route) => {
    authorizations.notifications = route.request().headers().authorization

    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        items: [],
        unread_count: 0,
      }),
    })
  })

  await page.route('**/api/v1/admin/orders?*', async (route) => {
    authorizations.orders = route.request().headers().authorization

    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        items: [],
        total: 0,
      }),
    })
  })

  await page.goto('/admin/orders?status=pending#orders')

  await expect(page).toHaveURL(/\/admin\/login$/)
  await expect(
    page.getByRole('heading', { name: 'Admin sign in' }),
  ).toBeVisible()

  await page.getByLabel('Email').fill('  admin@example.com  ')
  await page.getByLabel('Password').fill('AdminPassword123!')
  await page.getByRole('button', { name: 'Sign in' }).click()

  await expect(page).toHaveURL(/\/admin\/orders\?status=pending#orders$/)
  await expect(
    page.getByRole('heading', { name: 'Orders', exact: true }),
  ).toBeVisible()

  expect(submittedCredentials).toEqual({
    email: 'admin@example.com',
    password: 'AdminPassword123!',
  })

  expect(authorizations.profile).toBe('Bearer e2e-admin-token')
  await expect.poll(() => authorizations.notifications).toBe('Bearer e2e-admin-token')
  expect(authorizations.orders).toBe('Bearer e2e-admin-token')

  const storedTokens = await page.evaluate(() => ({
    admin: sessionStorage.getItem('leasyt_admin_access_token'),
    customer: sessionStorage.getItem('leasyt_access_token'),
    adminLocal: localStorage.getItem('leasyt_admin_access_token'),
  }))

  expect(storedTokens).toEqual({
    admin: 'e2e-admin-token',
    customer: null,
    adminLocal: null,
  })
})

test('failed admin login displays the backend authentication error', async ({ page }) => {
  let submittedCredentials = null

  await page.route('**/api/v1/admin/auth/login', async (route) => {
    submittedCredentials = route.request().postDataJSON()

    await route.fulfill({
      status: 401,
      contentType: 'application/json',
      body: JSON.stringify({
        detail: 'Invalid administrator email or password.',
      }),
    })
  })

  await page.goto('/admin/login')

  await page.getByLabel('Email').fill('admin@example.com')
  await page.getByLabel('Password').fill('WrongPassword123!')
  await page.getByRole('button', { name: 'Sign in' }).click()

  await expect(page.getByRole('alert')).toContainText(
    'Invalid administrator email or password.',
  )
  await expect(page).toHaveURL(/\/admin\/login$/)
  await expect(
    page.getByRole('heading', { name: 'Admin sign in' }),
  ).toBeVisible()

  expect(submittedCredentials).toEqual({
    email: 'admin@example.com',
    password: 'WrongPassword123!',
  })

  expect(
    await page.evaluate(() =>
      sessionStorage.getItem('leasyt_admin_access_token'),
    ),
  ).toBeNull()
})
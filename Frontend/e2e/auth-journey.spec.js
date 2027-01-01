import { expect, test } from '@playwright/test'

test('customer can log in and return to the protected cart page', async ({ page }) => {
  let submittedCredentials = null
  let profileAuthorization = null
  let cartAuthorization = null

  await page.route('**/api/v1/auth/login', async (route) => {
    submittedCredentials = route.request().postDataJSON()

    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        access_token: 'e2e-customer-token',
        token_type: 'bearer',
      }),
    })
  })

  await page.route('**/api/v1/auth/me', async (route) => {
    profileAuthorization = route.request().headers().authorization

    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        id: '33333333-3333-4333-8333-333333333333',
        email: 'customer@example.com',
        full_name: 'E2E Customer',
        phone: '9999999999',
        is_active: true,
        email_verified: true,
        created_at: '2027-01-01T00:00:00Z',
      }),
    })
  })

  await page.route('**/api/v1/cart', async (route) => {
    cartAuthorization = route.request().headers().authorization

    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ items: [] }),
    })
  })

  await page.goto('/cart')

  await expect(page).toHaveURL(/\/login$/)
  await expect(
    page.getByRole('heading', { name: 'Welcome back' }),
  ).toBeVisible()

  await page.getByLabel('Email address').fill('customer@example.com')
  await page.locator('#login-password').fill('DemoPassword123!')
  await page.getByRole('button', { name: 'Login' }).click()

  await expect(page).toHaveURL(/\/cart$/)
  await expect(
    page.getByRole('heading', { name: 'Your rental cart is empty' }),
  ).toBeVisible()

  expect(submittedCredentials).toEqual({
    email: 'customer@example.com',
    password: 'DemoPassword123!',
  })

  expect(profileAuthorization).toBe('Bearer e2e-customer-token')
  expect(cartAuthorization).toBe('Bearer e2e-customer-token')

  expect(
    await page.evaluate(() => sessionStorage.getItem('leasyt_access_token')),
  ).toBe('e2e-customer-token')

  expect(
    await page.evaluate(() => localStorage.getItem('leasyt_access_token')),
  ).toBeNull()
})

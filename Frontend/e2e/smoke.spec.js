import { expect, test } from '@playwright/test'

test('homepage loads with mocked product response', async ({ page }) => {
  await page.route('**/api/v1/products**', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({ items: [] }),
    })
  })

  await page.goto('/')

  await expect(page.locator('main')).toBeVisible()
  await expect(
    page.getByText('No rental products are available right now.'),
  ).toBeVisible()
})

test('unauthenticated customer is redirected from cart to login', async ({ page }) => {
  await page.goto('/cart')

  await expect(page).toHaveURL(/\/login$/)
  await expect(
    page.getByRole('heading', { name: 'Welcome back' }),
  ).toBeVisible()
})

test('unauthenticated visitor is redirected from admin orders to admin login', async ({ page }) => {
  await page.goto('/admin/orders')

  await expect(page).toHaveURL(/\/admin\/login$/)
  await expect(
    page.getByRole('heading', { name: 'Admin sign in' }),
  ).toBeVisible()
})

test('customer login displays email and password validation errors', async ({ page }) => {
  await page.goto('/login')

  await page.getByLabel('Email address').fill('invalid-email')
  await page.getByLabel('Email address').blur()

  await expect(
    page.getByText('Please enter a valid email address.'),
  ).toBeVisible()

  await page.locator('#login-password').fill('short')
  await page.locator('#login-password').blur()

  await expect(
    page.getByText('Password must be at least 8 characters.'),
  ).toBeVisible()
})
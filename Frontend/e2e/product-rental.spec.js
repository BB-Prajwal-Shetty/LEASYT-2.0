import { expect, test } from '@playwright/test'

test('unauthenticated visitor is redirected to login when adding a product to cart', async ({ page }) => {
  let cartPostAttempted = false

  await page.route('**/api/v1/products/test-product', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        id: '11111111-1111-4111-8111-111111111111',
        name: 'Demo Camera',
        slug: 'test-product',
        description: 'A demo camera for rental-flow testing.',
        daily_rental_price: '250.00',
        security_deposit: '1000.00',
        is_featured: false,
        category: {
          id: '22222222-2222-4222-8222-222222222222',
          name: 'Gadgets',
          slug: 'gadgets',
        },
        images: [],
        attributes: [],
      }),
    })
  })

  await page.route('**/cart/items', async (route) => {
    if (route.request().method() === 'POST') {
      cartPostAttempted = true
    }

    await route.fulfill({
      status: 401,
      contentType: 'application/json',
      body: JSON.stringify({ detail: 'Authentication required.' }),
    })
  })

  await page.goto('/products/test-product')

  await expect(
    page.getByRole('heading', { name: 'Demo Camera' }),
  ).toBeVisible()

  await expect(
    page.getByRole('heading', { name: 'Plan your rental' }),
  ).toBeVisible()

  const addToCartButton = page.getByRole('button', { name: 'Add to Cart' })
  await expect(addToCartButton).toBeVisible()
  await expect(addToCartButton).toBeEnabled()

  await addToCartButton.click()

  await expect(page).toHaveURL(/\/login$/)
  await expect(
    page.getByRole('heading', { name: 'Welcome back' }),
  ).toBeVisible()

  expect(cartPostAttempted).toBe(false)
})

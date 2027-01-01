import { expect, test } from '@playwright/test'

const CUSTOMER_TOKEN = 'e2e-workflow-customer-token'
const ADMIN_TOKEN = 'e2e-workflow-admin-token'

const customerProfile = {
  id: '33333333-3333-4333-8333-333333333333',
  email: 'customer@example.com',
  full_name: 'E2E Customer',
  phone: '9876543210',
  is_active: true,
  email_verified: true,
  created_at: '2027-01-01T00:00:00Z',
}

const adminProfile = {
  id: '44444444-4444-4444-8444-444444444444',
  email: 'admin@example.com',
  full_name: 'E2E Administrator',
  is_active: true,
  roles: ['super_admin'],
}

const cartItem = {
  id: 'e2e-cart-item',
  product: {
    id: 'e2e-product',
    name: 'E2E Demo Camera',
    slug: 'e2e-demo-camera',
    daily_rental_price: '100.00',
    security_deposit: '500.00',
  },
  quantity: 1,
  rental_duration_days: 2,
  rental_start_date: '2099-01-01',
  rental_subtotal: '200.00',
  security_deposit_total: '500.00',
}

function cartResponse(items = [cartItem]) {
  return {
    items,
    item_count: items.reduce((total, item) => total + item.quantity, 0),
    rental_subtotal: items.reduce(
      (total, item) => total + Number(item.rental_subtotal),
      0,
    ).toFixed(2),
    security_deposit_total: items.reduce(
      (total, item) => total + Number(item.security_deposit_total),
      0,
    ).toFixed(2),
    estimated_total: items.reduce(
      (total, item) =>
        total +
        Number(item.rental_subtotal) +
        Number(item.security_deposit_total),
      0,
    ).toFixed(2),
  }
}

async function fulfillJson(route, body, status = 200) {
  await route.fulfill({
    status,
    contentType: 'application/json',
    body: JSON.stringify(body),
  })
}

async function authenticateCustomer(page) {
  await page.addInitScript((token) => {
    window.sessionStorage.setItem('leasyt_access_token', token)
  }, CUSTOMER_TOKEN)

  await page.route('**/api/v1/auth/me', (route) =>
    fulfillJson(route, customerProfile),
  )
}

async function authenticateAdmin(page) {
  await page.addInitScript((token) => {
    window.sessionStorage.setItem('leasyt_admin_access_token', token)
  }, ADMIN_TOKEN)

  await page.route('**/api/v1/admin/auth/me', (route) =>
    fulfillJson(route, adminProfile),
  )

  await page.route('**/api/v1/admin/notifications?limit=30', (route) =>
    fulfillJson(route, { items: [], unread_count: 0 }),
  )
}

test('customer can increase cart quantity and the updated cart is displayed', async ({
  page,
}) => {
  await authenticateCustomer(page)

  let patchBody = null

  await page.route('**/api/v1/cart', (route) =>
    fulfillJson(route, cartResponse()),
  )

  await page.route('**/api/v1/cart/items/e2e-cart-item', async (route) => {
    if (route.request().method() === 'PATCH') {
      patchBody = route.request().postDataJSON()

      const updatedItem = {
        ...cartItem,
        quantity: 2,
        rental_subtotal: '400.00',
        security_deposit_total: '1000.00',
      }

      await fulfillJson(route, cartResponse([updatedItem]))
      return
    }

    await route.continue()
  })

  await page.goto('/cart')

  await expect(
    page.getByRole('heading', { name: 'E2E Demo Camera' }),
  ).toBeVisible()

  await page.getByRole('button', {
    name: 'Increase quantity for E2E Demo Camera',
  }).click()

  await expect(page.locator('.cart-stepper-value').filter({
    hasText: /^2$/,
  })).toBeVisible()

  expect(patchBody).toEqual({ quantity: 2 })
})

test('customer can remove a cart item and see the empty-cart state', async ({
  page,
}) => {
  await authenticateCustomer(page)

  let cartReads = 0
  let deleteAttempted = false
  let itemRemoved = false

  await page.route('**/api/v1/cart', async (route) => {
    cartReads += 1
    await fulfillJson(
      route,
      itemRemoved ? cartResponse([]) : cartResponse(),
    )
  })

  await page.route('**/api/v1/cart/items/e2e-cart-item', async (route) => {
    if (route.request().method() === 'DELETE') {
      deleteAttempted = true
      itemRemoved = true
      await route.fulfill({ status: 204, body: '' })
      return
    }

    await route.continue()
  })

  await page.goto('/cart')

  await expect(
    page.getByRole('heading', { name: 'E2E Demo Camera' }),
  ).toBeVisible()

  await page.getByRole('button', {
    name: 'Remove E2E Demo Camera from cart',
  }).click()

  await expect(
    page.getByRole('heading', { name: 'Your rental cart is empty' }),
  ).toBeVisible()

  expect(deleteAttempted).toBe(true)
  expect(cartReads).toBeGreaterThanOrEqual(2)
})

test('customer can complete prototype checkout and submit an order', async ({
  page,
}) => {
  await authenticateCustomer(page)

  let addressPayload = null
  let orderPayload = null

  const createdAddress = {
    id: 'e2e-address-id',
    full_name: 'E2E Customer',
    phone: '9876543210',
    address_line_1: '12 Demo Street',
    address_line_2: null,
    locality: 'Indiranagar',
    landmark: null,
    city: 'Bengaluru',
    state: 'Karnataka',
    postal_code: '560038',
    is_default: true,
  }

  const createdOrder = {
    id: 'e2e-order-id',
    order_reference: 'ORD-E2E-0001',
    status: 'pending',
    address: { recipient_name: 'E2E Customer' },
    items: [],
    rental_subtotal: '200.00',
    discount_amount: '0.00',
    delivery_fee: '99.00',
    security_deposit: '500.00',
    estimated_total: '799.00',
    payment_method: 'google-pay',
    created_at: '2027-01-01T00:00:00Z',
  }

  await page.route('**/api/v1/cart', (route) =>
    fulfillJson(route, cartResponse()),
  )

  await page.route('**/api/v1/addresses', async (route) => {
    if (route.request().method() === 'POST') {
      addressPayload = route.request().postDataJSON()
      await fulfillJson(route, createdAddress, 201)
      return
    }

    await fulfillJson(route, [])
  })

  await page.route('**/api/v1/orders', async (route) => {
    if (route.request().method() === 'POST') {
      orderPayload = route.request().postDataJSON()
      await fulfillJson(route, createdOrder, 201)
      return
    }

    await route.continue()
  })

  await page.goto('/checkout')

  await expect(
    page.getByRole('heading', { name: 'Checkout' }),
  ).toBeVisible()

  await page.locator('#checkout-full-name').fill('E2E Customer')
  await page.locator('#checkout-phone').fill('9876543210')
  await page.locator('#checkout-address-line-1').fill('12 Demo Street')
  await page.locator('#checkout-locality').fill('Indiranagar')
  await page.locator('#checkout-pin-code').fill('560038')

  await page.locator(
    'input[name="paymentMethod"][value="google-pay"]',
  ).check()

  await page.getByRole('button', { name: 'Place order' }).click()

  await expect(page).toHaveURL(/\/order-confirmation\/e2e-order-id$/)
  await expect(page.getByRole('heading', { name: 'ORD-E2E-0001' })).toBeVisible()
  await expect(page.locator('.order-confirmation-heading').getByText(/no live payment was processed/i)).toBeVisible()

  expect(addressPayload).toMatchObject({
    full_name: 'E2E Customer',
    phone: '9876543210',
    address_line_1: '12 Demo Street',
    locality: 'Indiranagar',
    city: 'Bengaluru',
    state: 'Karnataka',
    postal_code: '560038',
    is_default: true,
  })

  expect(orderPayload).toEqual({
    address_id: 'e2e-address-id',
    payment_method: 'google-pay',
  })
})

test('signed-in customer can view an empty order history', async ({ page }) => {
  await authenticateCustomer(page)

  let requestAuthorization = null

  await page.route('**/api/v1/orders?*', async (route) => {
    if (route.request().method() === 'GET') {
      requestAuthorization = route.request().headers().authorization
      await fulfillJson(route, { items: [], total: 0 })
      return
    }

    await route.continue()
  })

  await page.goto('/my-orders')

  await expect(
    page.getByRole('heading', { name: 'My Orders' }),
  ).toBeVisible()

  await expect(
    page.getByText('Your rental history starts here'),
  ).toBeVisible()

  expect(requestAuthorization).toBe(`Bearer ${CUSTOMER_TOKEN}`)
})

test('admin can advance a pending order to confirmed from the orders list', async ({
  page,
}) => {
  await authenticateAdmin(page)

  const order = {
    id: 'e2e-admin-order-id',
    order_reference: 'ORD-E2E-ADMIN-0001',
    customer: {
      full_name: 'E2E Customer',
      email: 'customer@example.com',
    },
    created_at: '2027-01-01T00:00:00Z',
    item_count: 1,
    estimated_total: '799.00',
    status: 'pending',
  }

  let statusPayload = null
  let statusAuthorization = null

  await page.route('**/api/v1/admin/orders?*', (route) =>
    fulfillJson(route, { items: [order], total: 1 }),
  )

  await page.route('**/api/v1/admin/orders/*/status', async (route) => {
    if (route.request().method() === 'PATCH') {
      statusPayload = route.request().postDataJSON()
      statusAuthorization = route.request().headers().authorization

      await fulfillJson(route, {
        ...order,
        status: 'confirmed',
        updated_at: '2027-01-01T00:10:00Z',
      })
      return
    }

    await route.continue()
  })

  await page.goto('/admin/orders')

  await expect(
    page.getByRole('heading', { name: 'Orders', exact: true }),
  ).toBeVisible()

  await expect(page.getByRole('link', { name: 'ORD-E2E-ADMIN-0001', exact: true })).toBeVisible()

  await page.getByLabel(
    'Update status for order ORD-E2E-ADMIN-0001',
  ).selectOption('confirmed')

  await expect(page.getByRole('status')).toContainText(
    'Order ORD-E2E-ADMIN-0001 updated to Confirmed.',
  )

  expect(statusPayload).toEqual({ status: 'confirmed' })
  expect(statusAuthorization).toBe(`Bearer ${ADMIN_TOKEN}`)
})
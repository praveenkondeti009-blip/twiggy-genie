// Small client-side preferences (values the backend profile model does not store).
const ADDRESS_KEY = 'twiggy_delivery_address'

export function getDeliveryAddress() {
  try {
    return window.localStorage.getItem(ADDRESS_KEY) || ''
  } catch {
    return ''
  }
}

export function setDeliveryAddress(value) {
  try {
    if (value) {
      window.localStorage.setItem(ADDRESS_KEY, value)
    } else {
      window.localStorage.removeItem(ADDRESS_KEY)
    }
  } catch {
    // ignore storage failures
  }
}

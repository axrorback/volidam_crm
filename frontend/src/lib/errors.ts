import { ApiError } from '../api/client'

const MESSAGES: Record<string, string> = {
  NETWORK: "Internet aloqasi yo'q. Aloqani tekshirib, qayta urinib ko'ring.",
  RATE_LIMITED: "Juda ko'p so'rov yuborildi. Bir daqiqadan keyin urinib ko'ring.",
  PRODUCT_UNAVAILABLE: 'Bu mahsulot hozir sotuvda emas.',
  QUANTITY_LIMIT: "Bitta mahsulotdan ko'pi bilan 100 dona buyurtma qilish mumkin.",
  CART_EMPTY: "Savat bo'sh. Avval mahsulot tanlang.",
  CART_INVALID: "Savatdagi mahsulotlar o'zgardi. Savatni tekshirib, qayta urinib ko'ring.",
  ADDRESS_NOT_FOUND: 'Manzil topilmadi. Boshqa manzil tanlang.',
  CLICK_NOT_CONFIGURED: "Click orqali to'lov hozir ishlamayapti. Naqd to'lovni tanlang.",
  CLICK_UNAVAILABLE: "Click javob bermadi. Birozdan keyin qayta urinib ko'ring.",
  PAYMENT_IN_PROGRESS: "To'lov havolasi tayyorlanmoqda. Bir necha soniyadan keyin urinib ko'ring.",
  ORDER_NOT_PAYABLE: "Bu buyurtma to'lov kutayotgan holatda emas.",
  CANCELLATION_NOT_ALLOWED: "Kuryer buyurtmani olgan, endi bekor qilib bo'lmaydi.",
  REQUEST_IN_PROGRESS: "Buyurtmangiz yuborilmoqda. Bir necha soniyadan keyin urinib ko'ring.",
  ACCOUNT_SUSPENDED: "Hisobingiz to'xtatilgan. Yordam xizmatiga murojaat qiling.",
  INVALID_INIT_DATA: 'Sessiya muddati tugadi. Ilovani yopib, botdan qayta oching.',
  COURIER_NOT_AUTHORIZED: 'Kuryer ruxsatingiz bekor qilingan. Administratorga murojaat qiling.',
  COURIER_OFFLINE: 'Avval ishni boshlang.',
  COURIER_AT_CAPACITY: "Faol buyurtmalaringiz ko'p. Avval ularni yetkazing.",
  OFFER_EXPIRED: 'Taklif muddati tugadi.',
  OFFER_NOT_AVAILABLE: 'Bu taklif endi faol emas.',
  ORDER_ALREADY_ASSIGNED: 'Buyurtmani boshqa kuryer oldi.',
  INVALID_ORDER_STATE: "Buyurtma holati o'zgargan. Sahifa yangilandi.",
  INVALID_STATUS_TRANSITION: "Buyurtma holati o'zgargan. Sahifa yangilandi.",
  NO_PENDING_ASSIGNMENT: 'Bu buyurtma endi javobingizni kutmayapti.',
  CASH_NOT_CONFIRMED: 'Avval naqd pul olinganini belgilang.',
  PAYMENT_NOT_CONFIRMED: "Mijozning to'lovi hali tasdiqlanmagan.",
  REVIEW_PENDING: 'Bu yetkazishni administrator tekshiryapti.',
  PHOTO_REQUIRED: 'Yetkazilgan suvni rasmga oling.',
  LOCATION_REQUIRED: "Joylashuvingiz aniqlanmadi. Ruxsat berib, qayta urinib ko'ring.",
  PHOTO_STALE: 'Rasm eskirgan. Hozir yangi rasm oling.',
  DUPLICATE_PHOTO: 'Bu rasm avval ishlatilgan. Yangi rasm oling.',
  LOCATION_LOW_ACCURACY: "GPS aniqligi past. Ochiq joyga chiqib, qayta urinib ko'ring.",
  VALIDATION_ERROR: "Ma'lumotlarda xatolik bor. Kiritilgan maydonlarni tekshiring.",
}

export function errorText(error: unknown): string {
  const code = error instanceof ApiError ? error.code : ''
  return MESSAGES[code] ?? "Xatolik yuz berdi. Qayta urinib ko'ring."
}

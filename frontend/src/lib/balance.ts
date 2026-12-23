/** A customer's balance: below zero is a debt, above zero is money paid in advance. */
export const balanceLabel = (balance: string | number) => (Number(balance) < 0 ? 'Oldingi qarzingiz' : "Oldingi ortiqcha to'lovingiz")

/** What to hand to the courier: the order plus the old debt, or minus the old overpayment. */
export const cashToPay = (total: string | number, balance: string | number) => Math.max(0, Number(total) - Number(balance))

"""How to actually pay us.

A constant rather than a template because it is the same for every fleet: one
account, one reference format. It lives beside the billing code so that changing
the bank details is a one-line change in an obvious place, rather than a string
somebody has to find in a React component.

This is the whole of our collection machinery, and that is by design (§3.3). No
PSP, no card, no redirect — the invoice says where to send the money and
somebody records it when it lands. At two or three tenants that is a five-minute
job, and it is the only approach that does not require a Ghanaian legal entity.
"""

PAYMENT_INSTRUCTIONS = (
    "Pay by bank transfer in cedis, quoting your invoice number as the "
    "reference. Account details are on the invoice we email you; if you have "
    "not received it, contact support and we will resend it. "
    "Transfers usually clear within two working days, and we mark the invoice "
    "paid as soon as it lands."
)

# Quillfield Freight: customer service guide

*Version 7, updated 2026-06-02. For shippers and consignees.*

Quillfield Freight is a regional less-than-truckload (LTL) carrier. We move palletised freight between five
terminals and deliver to businesses within each terminal's area.

| Terminal | Code | Local time |
|---|---|---|
| Chicago | CHI | Central |
| Indianapolis | IND | Eastern |
| Memphis | MEM | Central |
| Atlanta | ATL | Eastern |
| Dallas | DAL | Central |

## Your PRO number

Every shipment gets a PRO number when it is booked: `QF` followed by seven digits, for example `QF4100217`.
Quote it in every email and call. The PRO is printed on the bill of lading (BOL) and on every pallet label.

## Services

- **Standard.** Delivery in one to three business days, depending on the lane. The promised delivery date
  is shown on your booking confirmation.
- **Guaranteed.** Delivery on the promised date. If we miss it for a reason within our control, you get a
  **service credit of 100% of the linehaul charge**, applied to your next invoice. Weather and consignee
  problems (refused freight, a closed dock, a wrong address) are outside our control.

Business days are Monday to Friday, excluding US federal holidays. Delivery dates are in the local time of
the delivering terminal.

## Weights and dimensions

Declare weight in **kilograms** on the BOL and in the booking API. The heaviest piece (pallet or crate) we
accept is **1,000 kg**; heavier pieces need our heavy-haul partner and a quote.

## Tracking

Each shipment moves through these scans:

| Scan | Meaning |
|---|---|
| PU | Picked up from the shipper |
| DP | Departed a terminal |
| AR | Arrived at a terminal |
| OD | Out for delivery |
| DL | Delivered (signed for) |

Tracking is available by phone, by email to customer.service@quillfield.example.com, and in the shipper
portal. All scan times are shown in UTC in the portal and the API.

## When something goes wrong

When a shipment cannot move as planned, the terminal records an **exception** and we contact you. The
exception codes are listed in our operations binder; the common ones are weather delays, damage, refused
freight, address problems and missed delivery appointments.

- **Damage.** Note it on the delivery receipt before signing. Claims go to claims@quillfield.example.com
  within 9 months of delivery. Do not discard damaged freight or packaging until the claim is settled.
- **Refused freight.** We hold refused freight for 5 business days while the shipper decides: return,
  reroute or dispose. Storage is charged from day 3.
- **Missed appointment.** We rebook the next available appointment and tell you the new date.

We aim to tell you about an exception **the same business day**.

# E2 · Shop

Why: a fixture epic for the tests of E11-F11-07 (amend, crissp approve amendment).

## E2-F1 · Orders                                                                        [doing]
Why        the customer's orders

### E2-F1-01 · List the orders                                                           [doing] [M]
Why        a customer sees their orders
What       a list of the orders, newest first
Done when  AC-1: the list shows every order.
Tests      test_orders.py
Standards  —
Depends    —

### E2-F1-02 · Cancel an order                                                           [todo] [S]
Why        a customer cancels an order
What       a cancel button
Done when  AC-1: a cancelled order is gone.
Tests      test_cancel.py
Standards  —
Depends    —

### E2-F1-03 · Show an order                                                             [done] [S]
Why        a customer opens one order
What       the order's page
Done when  AC-1: the page shows the order.
Tests      test_order.py
Standards  —
Depends    —

### E2-F1-04 · Export the orders                                                         [todo] [S]
Why        a customer keeps their orders
What       a download

## E2-F2 · Payments                                                                      [todo]
Why        the customer pays

### E2-F2-01 · Pay by card                                                               [todo] [M]
Why        a customer pays by card
What       a card form
Done when  AC-1: a paid order says paid.
Tests      test_pay.py
Standards  —
Depends    —

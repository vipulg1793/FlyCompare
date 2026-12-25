# FlyCompare – Website Features & Project Requirements

Complete point-wise list of features for a flight comparison website, similar to Skyscanner.

## 1. Customer Registration and Login

1. Customer registration using name, email ID and mobile number.
2. Create a unique login ID and password.
3. Secure customer login and logout.
4. Customer profile management.
5. Store customer registration details in the database.

## 2. Flight Search

6. Search flights by selecting departure airport and destination airport.
7. Search for one-way flights.
8. Search for round-trip flights.
9. Select departure date and return date.
10. Select number of passengers.
11. Select travel class (Economy, Premium Economy, Business and First Class).
12. Airport search using airport name or airport code.

## 3. Flight Price Comparison

13. Compare flight prices from at least three flight-booking API providers:
    - OctoTrip
    - Ktemia
    - Ignav
14. Display available airlines and flight options.
15. Display flight prices from different booking providers.
16. Arrange flight results from lowest to highest price.
17. Identify and highlight the cheapest available flight.
18. Display departure time and arrival time.
19. Display total journey duration.
20. Display direct and connecting flights.
21. Display number of stops.
22. Display available baggage information where provided.
23. Display the booking provider's name and available booking link.

## 4. Flight Booking Redirection

24. Customer selects the preferred flight.
25. Display a Book Now option.
26. Redirect the customer directly to the selected airline or booking provider's website.
27. Allow customers to complete their ticket booking on the provider's website.
28. Record selected flight and booking-provider click information in the database.

## 5. Live Flight Tracking

29. Create a separate Flight Tracking page.
30. Search flights using flight number.
31. Retrieve available real-time flight information using OpenSky or Aviationstack.
32. Display airline name and flight number.
33. Display departure and arrival airports.
34. Display current flight status, where available.
35. Display aircraft location on an interactive map, where supported.
36. Display flight route and aircraft movement.
37. Provide a PNR search option, subject to authorised airline or booking-system API access.

## 6. Customer Database – PostgreSQL

38. Store customer registration details.
39. Store customer login-related account information securely.
40. Store flight search history.
41. Store departure and destination details.
42. Store selected travel dates.
43. Store flight comparison results.
44. Store selected airlines and booking providers.
45. Store booking redirection/click history.
46. Store flight-tracking search history.

## 7. Power BI Integration

47. Connect the PostgreSQL database to Power BI.
48. Create a customer analytics dashboard.
49. Display total registered customers.
50. Display most frequently searched destinations.
51. Display most popular airlines.
52. Display average flight prices.
53. Display cheapest flight options.
54. Display most frequently selected booking providers.
55. Display customer search trends month-wise.
56. Display flight-search and booking-redirection analytics.

## 8. Website Administration

57. Create an administrator login.
58. View registered customers.
59. View customer flight searches.
60. View flight search and booking-redirection statistics.
61. Monitor API usage and errors.
62. Manage website data through the Django Admin Panel.

## 9. Website Design and Accessibility

63. Professional website design similar to Skyscanner.
64. Responsive design for desktop, laptop, tablet and mobile.
65. Separate Home, Login, Registration, Flight Search, Flight Results and Flight Tracking pages.
66. Easy navigation between website features.
67. Display appropriate messages when no flights are available.
68. Display API errors and search failures clearly.

## 10. Technology and Development Requirements

| Component | Selected technology |
|---|---|
| Programming language | Python |
| Backend framework | Django |
| Frontend | HTML, CSS, Bootstrap, JavaScript |
| Database | PostgreSQL |
| Flight search APIs | OctoTrip, Ktemia, Ignav |
| Flight tracking | OpenSky / Aviationstack |
| Analytics | Microsoft Power BI |
| Maps | Leaflet |
| Development software | VS Code |
| Operating system | Windows |
| Initial hosting | Local computer |
| Project budget | Free tools and free API tiers |

---

## Appendix: Starter code status (24 December 2026)

**In the starter:** registration and login, one-way and round-trip search, price sorting with the cheapest highlighted, booking redirection with click logging, flight tracking page, Django admin, PostgreSQL support.

**Tested:** search, registration, login and tracking pages load in demo mode. Live APIs are not yet tested.

**Partly done or pending:**

- OctoTrip is not connected.
- Ktemia handles one adult in economy only, and its result fields need checking.
- Airport search by name, baggage details, profile editing, PNR search, OpenSky, flight route line and API usage monitoring are pending.
- The Power BI dashboard has to be built in Power BI.

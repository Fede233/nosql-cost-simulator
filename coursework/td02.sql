-- Q1
SELECT S.quantity, S.location
FROM Stock S
WHERE S.IDP = $IDP AND S.IDW = $IDW;

-- Q2
SELECT P.name, P.price
FROM Product P
WHERE P.brand = 'Apple';

-- Q3
SELECT O.IDP, O.quantity
FROM OrderLine O
WHERE O.date = $date;

-- Q4
SELECT P.name, S.quantity
FROM Stock S JOIN Product P ON S.IDP = P.IDP
WHERE S.IDW = $IDW;

-- Q5
SELECT P.name, P.price, S.IDW, S.quantity
FROM Product P JOIN Stock S ON P.IDP = S.IDP
WHERE P.brand = 'Apple';

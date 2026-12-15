-- C1
SELECT O.IDP, O.date, O.quantity
FROM OrderLine O
WHERE O.IDC = $IDC;

-- C2
SELECT S.IDW, SUM(S.quantity) AS total
FROM Stock S
GROUP BY S.IDW;

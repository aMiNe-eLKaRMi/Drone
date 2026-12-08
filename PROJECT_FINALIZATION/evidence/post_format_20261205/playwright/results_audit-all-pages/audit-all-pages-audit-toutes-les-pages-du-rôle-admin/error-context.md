# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: audit-all-pages.spec.ts >> audit : toutes les pages du rôle admin
- Location: e2e/audit-all-pages.spec.ts:27:3

# Error details

```
Error: problèmes détectés

expect(received).toEqual(expected) // deep equality

- Expected  -   1
+ Received  + 296

- Array []
+ Array [
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4800",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4807",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4799",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4797",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4798",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4795",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4794",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4796",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4793",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4791",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4792",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4790",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4689",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4688",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4687",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4686",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4685",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4684",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4683",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4682",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4681",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4679",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4680",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4548",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4549",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4547",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4546",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4544",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4545",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4543",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4542",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4541",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4539",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4540",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4538",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4420",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4422",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4419",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4421",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4417",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4418",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4344",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4342",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4343",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4341",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4339",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4340",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4338",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4193",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4337",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4192",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4190",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4191",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4189",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4188",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4187",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4185",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4049",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4186",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4048",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4047",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4046",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4045",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4042",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4044",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4043",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4041",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4040",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3921",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4039",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3922",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3920",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3919",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3918",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3914",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3917",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3916",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3915",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3912",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3913",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3809",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3786",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3911",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3808",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3785",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3784",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3783",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3782",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3781",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3779",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3780",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3673",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3672",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3671",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3670",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3669",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3668",
+   "desktop /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3667",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4807",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4800",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4799",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4798",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4797",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4796",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4795",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4793",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4794",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4792",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4791",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4688",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4687",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4790",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4689",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4686",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4685",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4683",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4684",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4682",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4681",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4680",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4549",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4679",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4548",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4547",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4545",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4546",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4543",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4544",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4542",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4541",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4539",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4540",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4421",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4420",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4538",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4422",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4418",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4419",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4417",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4343",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4342",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4344",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4341",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4340",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4339",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4193",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4338",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4192",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4337",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4191",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4190",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4189",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4187",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4188",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4186",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4185",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4049",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4045",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4047",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4046",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4048",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4043",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4044",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4042",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4041",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4039",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3921",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4040",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3922",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3920",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3919",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3916",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3917",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3918",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3915",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3912",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3913",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3914",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3809",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3911",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3808",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3785",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3786",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3783",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3784",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3781",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3782",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3779",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3780",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3673",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3671",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3672",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3670",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3668",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3669",
+   "tablet /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3667",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4799",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4798",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4800",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4807",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4797",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4795",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4796",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4794",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4792",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4793",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4791",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4790",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4689",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4688",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4687",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4685",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4686",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4684",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4682",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4683",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4680",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4681",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4548",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4547",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4549",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4679",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4545",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4541",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4544",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4542",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4546",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4543",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4420",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4540",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4539",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4422",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4538",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4421",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4418",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4343",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4419",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4417",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4344",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4342",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4340",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4338",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4341",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4337",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4339",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4193",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4192",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4188",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4187",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4190",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4189",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4191",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4186",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4049",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4046",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4047",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4048",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4185",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4045",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4044",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4043",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4042",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4041",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4040",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/4039",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3922",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3921",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3920",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3918",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3919",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3917",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3915",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3916",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3914",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3913",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3912",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3911",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3809",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3808",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3786",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3785",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3784",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3783",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3782",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3780",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3781",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3673",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3779",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3672",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3671",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3670",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3669",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3667",
+   "mobile /app/anomalies · HTTP 404 · GET http://localhost:8081/api/attachments/3668",
+ ]
```

# Page snapshot

```yaml
- generic [ref=f36e3]:
  - complementary [ref=f36e4]:
    - link "résidia." [ref=f36e5] [cursor=pointer]:
      - /url: /app
    - button "Fermer le menu" [ref=f36e13] [cursor=pointer]
    - generic [ref=f36e23]:
      - text: Résidia Immobilier
      - generic [ref=f36e24]: Administrateur
    - navigation [ref=f36e27]:
      - link "Tableau de bord" [ref=f36e28] [cursor=pointer]:
        - /url: /app
      - generic [ref=f36e35]:
        - generic [ref=f36e36]: RÉSIDENCE
        - link "Résidence Saada" [ref=f36e37] [cursor=pointer]:
          - /url: /app/saada
      - generic [ref=f36e43]:
        - generic [ref=f36e44]: INSPECTIONS & RÉSULTATS
        - link "Inspections" [ref=f36e45] [cursor=pointer]:
          - /url: /app/inspections
        - link "Inspections terrain" [ref=f36e50] [cursor=pointer]:
          - /url: /app/inspections-terrain
        - link "Analyse intelligente" [ref=f36e55] [cursor=pointer]:
          - /url: /app/analyse-ia
        - link "Anomalies" [ref=f36e69] [cursor=pointer]:
          - /url: /app/anomalies
        - link "Rapports" [ref=f36e75] [cursor=pointer]:
          - /url: /app/reports
      - generic [ref=f36e81]:
        - generic [ref=f36e82]: CLIENTS & INTERVENTIONS
        - link "Clients" [ref=f36e83] [cursor=pointer]:
          - /url: /app/clients
        - link "Techniciens" [ref=f36e90] [cursor=pointer]:
          - /url: /app/technicians
        - link "Interventions" [ref=f36e94] [cursor=pointer]:
          - /url: /app/interventions
      - generic [ref=f36e98]:
        - generic [ref=f36e99]: MON ESPACE
        - link "Journal d’activité" [ref=f36e100] [cursor=pointer]:
          - /url: /app/audit
        - link "Mon profil" [ref=f36e104] [cursor=pointer]:
          - /url: /app/profil
    - generic [ref=f36e109]:
      - generic [ref=f36e110]:
        - paragraph [ref=f36e114]:
          - text: Un patrimoine suivi.
          - strong [ref=f36e115]: Une confiance durable.
        - generic [ref=f36e116]: À vos côtés, chaque jour.
      - button "LB Lina Benali Administrateur" [ref=f36e117] [cursor=pointer]:
        - generic [ref=f36e118]: LB
        - generic [ref=f36e119]:
          - strong [ref=f36e120]: Lina Benali
          - generic [ref=f36e121]: Administrateur
      - button "Se déconnecter" [ref=f36e125] [cursor=pointer]
  - generic [ref=f36e129]:
    - banner [ref=f36e130]:
      - generic [ref=f36e131]:
        - button "Ouvrir le menu" [ref=f36e132] [cursor=pointer]
        - strong [ref=f36e134]: Mon profil
      - generic [ref=f36e135]:
        - link "11 notifications non lues" [ref=f36e136] [cursor=pointer]:
          - /url: /app/notifications
        - link "LB" [ref=f36e141] [cursor=pointer]:
          - /url: /app/profil
    - main [ref=f36e142]:
      - generic [ref=f36e144]:
        - generic [ref=f36e145]: MON ESPACE
        - heading "Mon profil" [level=1] [ref=f36e146]
        - paragraph [ref=f36e147]: Vos informations personnelles et la sécurité de votre compte.
      - generic [ref=f36e148]:
        - generic [ref=f36e149]: LB
        - generic [ref=f36e150]:
          - heading "Lina Benali" [level=2] [ref=f36e151]
          - paragraph [ref=f36e152]: admin@residia.demo
        - generic [ref=f36e153]: Administrateur
      - generic [ref=f36e157]:
        - generic [ref=f36e158]:
          - generic [ref=f36e160]:
            - heading "Informations personnelles" [level=2] [ref=f36e161]
            - paragraph [ref=f36e162]: L’email d’identification est géré par votre administrateur.
          - generic [ref=f36e163]:
            - generic [ref=f36e164]:
              - text: Nom complet
              - textbox "Nom complet" [ref=f36e165]: Lina Benali
            - generic [ref=f36e166]:
              - text: Adresse email
              - textbox "Adresse email" [disabled] [ref=f36e167]: admin@residia.demo
            - generic [ref=f36e168]:
              - text: Téléphone
              - textbox "Téléphone" [ref=f36e169]: +212 661 000 101
            - button "Enregistrer" [ref=f36e170] [cursor=pointer]
        - generic [ref=f36e175]:
          - generic [ref=f36e177]:
            - heading "Modifier mon mot de passe" [level=2] [ref=f36e178]
            - paragraph [ref=f36e179]: La modification vous déconnectera de toutes vos sessions.
          - generic [ref=f36e180]:
            - generic [ref=f36e181]:
              - text: Mot de passe actuel
              - textbox "Mot de passe actuel" [ref=f36e182]
            - generic [ref=f36e183]:
              - text: Nouveau mot de passe
              - textbox "Nouveau mot de passe" [ref=f36e184]:
                - /placeholder: 12 caractères minimum
            - generic [ref=f36e185]:
              - text: Confirmer le nouveau mot de passe
              - textbox "Confirmer le nouveau mot de passe" [ref=f36e186]
            - button "Modifier le mot de passe" [ref=f36e187] [cursor=pointer]
      - generic [ref=f36e191]:
        - generic [ref=f36e193]:
          - heading "Liens de développement" [level=2] [ref=f36e194]
          - paragraph [ref=f36e195]: Réservés à l’administrateur en environnement de développement. Aucun mot de passe n’est envoyé.
        - generic [ref=f36e196]:
          - generic [ref=f36e197]:
            - generic [ref=f36e198]:
              - strong [ref=f36e199]: tech.1796612792066@residia-test.ma
              - paragraph [ref=f36e200]: Activation du compte · expire le 9 déc., 03:06
              - textbox "Lien pour tech.1796612792066@residia-test.ma" [ref=f36e201]: http://localhost:8081/activer?token=m5uqvoVZh2lIQPBtwWRy9Nw85n5orQhr6XsH72T4v5tb6ylh2LnxHQ
            - button "Copier le lien" [ref=f36e202] [cursor=pointer]
            - link "Ouvrir le lien" [ref=f36e206] [cursor=pointer]:
              - /url: http://localhost:8081/activer?token=m5uqvoVZh2lIQPBtwWRy9Nw85n5orQhr6XsH72T4v5tb6ylh2LnxHQ
          - generic [ref=f36e211]:
            - generic [ref=f36e212]:
              - strong [ref=f36e213]: tech.1796479428779@residia-test.ma
              - paragraph [ref=f36e214]: Activation du compte · expire le 7 déc., 14:03
              - textbox "Lien pour tech.1796479428779@residia-test.ma" [ref=f36e215]: http://localhost:8081/activer?token=Q42QiVMcL7q0X1LjsHhmAxB9Ph97lT2YFxbCsokgxwn22G27kEcP3A
            - button "Copier le lien" [ref=f36e216] [cursor=pointer]
            - link "Ouvrir le lien" [ref=f36e220] [cursor=pointer]:
              - /url: http://localhost:8081/activer?token=Q42QiVMcL7q0X1LjsHhmAxB9Ph97lT2YFxbCsokgxwn22G27kEcP3A
    - contentinfo [ref=f36e225]:
      - generic [ref=f36e226]: © 2026 Résidia
      - generic [ref=f36e227]: Votre patrimoine, en confiance.
```

# Test source

```ts
  1  | // Functional/visual audit crawler (30 Nov 2026): for each role, every link of
  2  | // the navigation, at desktop and mobile width. Fails on JS errors, CSP
  3  | // violations, failed static/API requests, HTTP >= 500 (and unexpected 4xx),
  4  | // blank pages and horizontal overflow. Screenshots are kept as evidence.
  5  | import { test, expect, type Page } from "@playwright/test";
  6  | import fs from "node:fs";
  7  | import path from "node:path";
  8  | import { credential } from "./saada-helpers";
  9  | 
  10 | const evidence = process.env.AUDIT_EVIDENCE_DIR || "test-results/audit-all-pages";
  11 | const roles = [
  12 |   { role: "admin", email: "admin@residia.demo" },
  13 |   { role: "client", email: "yasmine@residia.demo" },
  14 |   { role: "technicien", email: "amine@residia.demo" },
  15 | ];
  16 | const widths = [{ name: "desktop", width: 1440, height: 900 }, { name: "tablet", width: 820, height: 1180 }, { name: "mobile", width: 390, height: 844 }];
  17 | 
  18 | async function signIn(page: Page, email: string) {
  19 |   await page.goto("/connexion");
  20 |   await page.getByLabel("Adresse email").fill(email);
  21 |   await page.getByLabel("Mot de passe", { exact: true }).fill(credential("DEMO_PASSWORD"));
  22 |   await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  23 |   await expect(page.getByRole("heading", { name: /Bonjour,/ })).toBeVisible({ timeout: 30_000 });
  24 | }
  25 | 
  26 | for (const { role, email } of roles) {
  27 |   test(`audit : toutes les pages du rôle ${role}`, async ({ page }) => {
  28 |     test.setTimeout(600_000);
  29 |     const dir = path.join(evidence, role);
  30 |     fs.mkdirSync(dir, { recursive: true });
  31 |     const problems: string[] = [];
  32 |     let current = "";
  33 |     page.on("pageerror", (e) => problems.push(`${current} · pageerror · ${e.message}`));
  34 |     page.on("console", (m) => {
  35 |       if (m.type() === "error" && !/Failed to load resource: the server responded with a status of 40[134]/.test(m.text()))
  36 |         problems.push(`${current} · console.error · ${m.text().slice(0, 300)}`);
  37 |     });
  38 |     page.on("requestfailed", (r) => {
  39 |       const err = r.failure()?.errorText || "";
  40 |       if (!/ERR_ABORTED|NS_BINDING_ABORTED/.test(err)) problems.push(`${current} · requestfailed · ${r.url()} ${err}`);
  41 |     });
  42 |     page.on("response", (r) => {
  43 |       if (r.status() >= 500 || (r.status() >= 400 && !/\/api\/auth\/(me|refresh)/.test(r.url())))
  44 |         problems.push(`${current} · HTTP ${r.status()} · ${r.request().method()} ${r.url()}`);
  45 |     });
  46 |     await signIn(page, email);
  47 |     const links = await page.locator("nav a[href^='/app'], aside a[href^='/app']").evaluateAll((items) =>
  48 |       [...new Set(items.map((a) => (a as HTMLAnchorElement).getAttribute("href")!))]);
  49 |     expect(links.length, "la navigation doit proposer des pages").toBeGreaterThan(1);
  50 |     const report: any[] = [];
  51 |     for (const width of widths) {
  52 |       await page.setViewportSize({ width: width.width, height: width.height });
  53 |       for (const href of links) {
  54 |         current = `${width.name} ${href}`;
  55 |         const started = Date.now();
  56 |         await page.goto(href);
  57 |         await page.waitForLoadState("networkidle", { timeout: 20_000 }).catch(() => problems.push(`${current} · réseau jamais au repos (20 s)`));
  58 |         const main = page.locator("main");
  59 |         const text = (await main.innerText().catch(() => "")).trim();
  60 |         if (text.length < 40) problems.push(`${current} · page quasi vide (${text.length} caractères)`);
  61 |         if (/Une erreur est survenue|Something went wrong|undefined|NaN|\[object Object\]/.test(text))
  62 |           problems.push(`${current} · texte suspect : ${text.match(/Une erreur est survenue|Something went wrong|undefined|NaN|\[object Object\]/)![0]}`);
  63 |         const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  64 |         if (overflow > 1) problems.push(`${current} · débordement horizontal ${overflow}px`);
  65 |         // ISS-35: content clipped by an inner horizontal scroll (no page overflow).
  66 |         const clipped = await page.evaluate(() => [...document.querySelectorAll("main td, main th")]
  67 |           .filter((cell) => { const r = cell.getBoundingClientRect(); return r.width > 0 && r.right > window.innerWidth + 1; }).length);
  68 |         if (clipped) problems.push(`${current} · ${clipped} cellule(s) de tableau hors de l’écran`);
  69 |         const heading = await page.locator("main h1").first().innerText().catch(() => "");
  70 |         if (!heading) problems.push(`${current} · aucun titre h1`);
  71 |         const unlabeled = await page.locator("main button:visible").evaluateAll((items) => items.filter((b) =>
  72 |           !(b.textContent || "").trim() && !b.getAttribute("aria-label") && !b.getAttribute("title")).length);
  73 |         if (unlabeled) problems.push(`${current} · ${unlabeled} bouton(s) sans nom accessible`);
  74 |         report.push({ width: width.name, href, heading, ms: Date.now() - started, chars: text.length });
  75 |         await page.screenshot({ path: path.join(dir, `${width.name}${href.replace(/\//g, "_")}.png`), fullPage: true });
  76 |       }
  77 |     }
  78 |     fs.writeFileSync(path.join(dir, "report.json"), JSON.stringify({ links, report, problems }, null, 2));
> 79 |     expect(problems, "problèmes détectés").toEqual([]);
     |                                            ^ Error: problèmes détectés
  80 |   });
  81 | }
  82 | 
```
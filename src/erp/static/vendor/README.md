# Vendored web dependencies

These local assets keep ordinary UI and API documentation use independent of CDNs.

- Bootstrap **5.3.3** `dist/css/bootstrap.min.css`: [upstream release](https://github.com/twbs/bootstrap/tree/v5.3.3), with its [MIT license](bootstrap.LICENSE).
- Swagger UI **5.18.2** `swagger-ui-bundle.js` and `swagger-ui.css`: [upstream release](https://github.com/swagger-api/swagger-ui/tree/v5.18.2), with its [Apache 2.0 license](swagger.LICENSE) and [upstream attribution notice](swagger.NOTICE).

The vendored CSS and JavaScript files are unmodified upstream release artifacts. Keep their license headers, license files and attribution notices together when redistributing them. The root project MIT license does not replace these third-party terms.

Revisit pinned versions as part of dependency/security maintenance. CSS source-map comments reference optional development maps; runtime rendering does not require them.

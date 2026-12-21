# kaggle-puente-pub

Puente mínimo para operar cuadernos privados de Kaggle desde GitHub Actions.

- Solo se lanza a mano y solo lo corre el dueño; nunca en pull requests ni forks.
- La llave vive en el secreto `KAGGLE_API_TOKEN` y nunca se imprime.
- El registro solo muestra estados, cuota, versiones y resultados cifrados. El usuario sale como `@usuario`.

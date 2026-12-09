# Site container: the standard-library server on a distroless Python image
# (no shell, no package manager). Base image: gcr.io/distroless/python3-debian12,
# tag nonroot, pinned by digest.
FROM gcr.io/distroless/python3-debian12:nonroot@sha256:7d1042ce588ab97019fe95c24ffca7bc5a82ccdac572511d5e09bda4435c89c5
COPY server.py /app/server.py
EXPOSE 8080
ENTRYPOINT ["/usr/bin/python3.11", "-I", "-B", "/app/server.py"]

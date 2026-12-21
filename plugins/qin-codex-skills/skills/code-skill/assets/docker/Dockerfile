ARG BUILD_IMAGE=alpine:3.22@sha256:49340b346798875b5592e5d420241f2f9cfba5f47e62ebb1446a1b34734e898f
FROM ${BUILD_IMAGE} AS build
RUN apk add --no-cache g++ musl-dev
WORKDIR /src
COPY main.cpp .
RUN g++ -std=c++20 -O2 -DNDEBUG -ffunction-sections -fdata-sections \
    -Wl,--gc-sections -static -s -o /service main.cpp

FROM scratch
COPY --from=build /service /service
USER 65532:65532
ENTRYPOINT ["/service"]

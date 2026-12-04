function togglePassword(inputId, eye) {

    const input = document.getElementById(inputId);

    if (input.type === "password") {
        input.type = "text";
        eye.innerHTML = "🙈";
    } else {
        input.type = "password";
        eye.innerHTML = "👁️";
    }

}
# Project problem statement

Your task is to create a bot that can solve the game of wordle.

# How to use the wordle API

The wordle API is documented in https://wordle-api.we4shakthi.in/apidocs/. Check it out.

Your bot has to register itself by sending a POST request to https://wordle-api.we4shakthi.in/register with a body {"mode": "wordle", "name": "Your Name"}. This will return a id, which your bot will have to remember.

After that, your bot has to create a game for itself by sending a POST request to https://wordle-api.we4shakthi.in/create with a body {"id": "Whatever was returned by the previous call", "overwrite": true/false} **attaching the same cookie as returned by the register request**.

Once a game is created, the bot can make a guess by sending a POST request to https://wordle-api.we4shakthi.in/guess with a body {"id": "Whatever was used to create the game", "guess": "your five-letter guess"}. The game will give you feedback: a five-letter string comprised of R, G, or Y. R means the letter is not present in the correct answer; Y means the letter is present in the correct answer but not in this position, and G means the letter is present in the correct answer in the same position as your guessed word.

# What should the bot do?

All the correct answers are pulled from this list of five-letter words, https://gitlab.com/aruvi4/wordle-api/-/raw/main/words.txt . Download it. Your bot should select a word from this list and send it as a guess. It should then understand the feedback and make a better guess, since it now has some information about the correct word.

Present some statistics about how well the bot has performed, i.e., how many games it has won out of 1000, how many guesses it takes on average, etc.

# A word of warning

DO NOT make a client with which humans can play the game. That's boring. We need to create an automatic script that creates and wins the game by itself. Make sure to download the exact list of five-letter words I've given above; just any list of five-letter words won't help.
